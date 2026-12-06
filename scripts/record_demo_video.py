"""Generate a 4–5 minute narrated demonstration MP4 + SRT subtitles.

Uses Windows System.Speech TTS to synthesize clear voiceover audio segments,
captures live Playwright browser walkthrough scenes timed to each segment,
writes a standalone narration script + SRT subtitle track, and muxes into
an H.264 + AAC MP4 under the 5-minute hackathon limit.
"""

from __future__ import annotations

import shutil
import socket
import subprocess
import threading
import time
import wave
from pathlib import Path

import imageio_ffmpeg
import uvicorn
from playwright.sync_api import Page, sync_playwright

from specripple.api.app import app

SCENES: list[tuple[str, str, str]] = [
    (
        "01_opening",
        "Welcome to SpecRipple — evidence-grounded procurement change intelligence for construction supply chains. "
        "In mission-critical data center projects, long-lead switchgear and power equipment are ordered months before "
        "designs freeze. When an engineering revision increases short-circuit current rating from 50 kiloamperes to "
        "65 kiloamperes, a procurement manager cannot rely on a simple PDF text diff. We need to know exactly what "
        "breaks, what stays safe, and how to recover.",
        "Project Overview — Spec Revision Arrives",
    ),
    (
        "02_revisions_equiv",
        "Let us open Revision Intelligence for Project Meridian. SpecRipple's first specialist, Delta Intelligence, "
        "extracts clauses with exact source spans, aligns them semantically even when section numbers reorder, and "
        "normalizes physical units using Pint. Notice how 480 volts to 0.48 kilovolts and 3,000 amperes to 3.0 "
        "kiloamperes are recognized as equivalent rewrites and safely filtered out.",
        "Delta Intelligence — Equivalent Unit Rewrites Filtered",
    ),
    (
        "03_revisions_material",
        "Filtering down to genuine material revisions isolates three real technical changes: "
        "assembly short-circuit current rating raised from 50 to 65 kiloamperes, a compound feeder breaker "
        "interrupting rating revision, and mandatory power quality metering introduced by Engineering Addendum 01 "
        "using documented contract precedence rules.",
        "Delta Intelligence — Material Changes & Precedence",
    ),
    (
        "04_ripple_focused",
        "Next, Impact Intelligence builds an eight-layer dependency graph linking specifications to equipment, "
        "purchase orders, submittals, and milestones. Our signature Ripple Graph opens in Focused Path view so "
        "every node and edge is immediately readable. We can clearly trace the 65 kiloampere requirement into "
        "PO-102, which turns red as VIOLATED and invalidates its submittal approval.",
        "Ripple Graph — Focused Causal Dependency Path",
    ),
    (
        "05_ripple_preserved",
        "Expanding to the full dependency graph demonstrates SpecRipple's selective preservation principle. "
        "PO-101 already has certified 80 kiloampere equipment, so SpecRipple proves it remains SATISFIED with zero "
        "rework required. Meanwhile, PO-104 feeder breakers meet 65 kiloamperes and absorb administrative "
        "revalidation within 29 days of schedule float.",
        "Ripple Graph — Preserving Compliant Commitments",
    ),
    (
        "06_evidence_drawer",
        "Trustworthiness is enforced by our independent DocumentSnapshot verifier. Clicking Verify on any finding "
        "opens the Evidence Drawer, re-checking the source file's SHA-256 byte digest, exact page location, and "
        "verbatim quotation on disk. If even one byte of a source document changes, the snapshot invalidates "
        "immediately.",
        "Independent Evidence Verification (SHA-256 & Verbatim Spans)",
    ),
    (
        "07_unresolved_rfi",
        "Equally critical is knowing when not to guess. In Human Review and RFIs, PO-103 omits its SCCR "
        "datasheet value, and PO-105 lists a 65 kiloampere breaker interrupting rating without an assembly SCCR — "
        "a classic NEC 110.10 trap. SpecRipple refuses to conflate AIC with SCCR, keeps both UNRESOLVED, and "
        "drafts targeted RFIs awaiting human authorization.",
        "Human Review — AIC vs. SCCR Trap & Targeted RFIs",
    ),
    (
        "08_recovery_pareto",
        "To resolve PO-102, Recovery Intelligence runs OR-Tools CP-SAT jointly across procurement constraints and "
        "CPM schedule precedence. It automatically rejects an unapproved 12,000 dollar safety-critical waiver and "
        "an over-budget charter flight, then computes four exact Pareto-optimal recovery plans trading 145,000 to "
        "250,000 dollars against 4 to 18 days of project delay. Because open RFIs remain on other packages, "
        "readiness is honestly labeled as conditional partial recovery.",
        "Recovery Intelligence — CP-SAT Cost-vs-Delay Pareto Frontier",
    ),
    (
        "09_schedule_gantt",
        "Schedule Intelligence compares the original baseline against the selected recovery plan. "
        "We see the critical path flowing through Data Hall B switchgear delivery and commissioning, while feeder "
        "breakers on PO-104 retain 29 days of float.",
        "Schedule Intelligence — Critical Path vs. Float",
    ),
    (
        "10_simulator",
        "In the Counterfactual Simulator, a procurement manager can test what-if scenarios without altering any live "
        "purchase order. Let us tighten constraints and re-run the real CP-SAT optimizer to see how the "
        "recommended plan and completion day shift under hypothetical assumptions.",
        "Counterfactual Simulator — Live Re-Optimization",
    ),
    (
        "11_certificate",
        "From any completed assessment, SpecRipple exports a Procurement Change Decision Certificate in both PDF "
        "and machine-readable JSON, recording material changes, preserved commitments, open RFIs, Pareto "
        "trade-offs, document hashes, and clear decision-support disclaimers.",
        "Procurement Change Decision Certificate (PDF & JSON)",
    ),
    (
        "12_mcp_console",
        "SpecRipple is built as an interoperable vertical specialist suite for Kaya's Amber agent. Our official "
        "Python MCP server exposes nine typed tools over stdio, backed by persistent SQLite stage checkpoints and "
        "verified by an independent Amber integration simulator.",
        "Agent & MCP Console — Genuine Amber Interoperability",
    ),
    (
        "13_benchmarks",
        "Finally, Benchmark Laboratory renders measured results from our frozen evaluation harness: "
        "97.9 percent material change F1 and 100 percent verbatim evidence verification on held-out Test A, "
        "100 percent cross-domain Test B accuracy, zero optimality gap across 25 multi-PO contention challenges, "
        "and over 100x faster 520-commitment scaling — all running offline at zero external API cost. Thank you.",
        "Benchmark Laboratory — Verified Accuracy, Calibration & Scale",
    ),
]


def _free_port() -> int:
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as s:
        s.bind(("127.0.0.1", 0))
        return int(s.getsockname()[1])


def _fmt_srt_time(seconds: float) -> str:
    ms = int(round(seconds * 1000))
    hrs, rem = divmod(ms, 3_600_000)
    mins, rem = divmod(rem, 60_000)
    secs, ms_rem = divmod(rem, 1000)
    return f"{hrs:02d}:{mins:02d}:{secs:02d},{ms_rem:03d}"


def _synthesize_tts_segments(tts_dir: Path) -> list[tuple[str, str, str, Path, float]]:
    """Synthesize each voiceover segment to WAV via Windows System.Speech and measure exact durations."""
    tts_dir.mkdir(parents=True, exist_ok=True)
    ps_lines = [
        "Add-Type -AssemblyName System.Speech",
        "$synth = New-Object System.Speech.Synthesis.SpeechSynthesizer",
        "$synth.Rate = 1",
    ]
    wav_paths: list[Path] = []
    for sid, text, _ in SCENES:
        wp = tts_dir / f"{sid}.wav"
        wav_paths.append(wp)
        safe_txt = text.replace("—", ",").replace("–", " to ").replace('"', "'")
        ps_lines.append(f'$synth.SetOutputToWaveFile("{wp}")')
        ps_lines.append(f'$synth.Speak("{safe_txt}")')
    ps_lines.append("$synth.SetOutputToDefaultAudioDevice()")
    ps_script = tts_dir / "gen_tts.ps1"
    ps_script.write_text("\n".join(ps_lines), encoding="utf-8-sig")

    subprocess.run(
        ["powershell", "-ExecutionPolicy", "Bypass", "-File", str(ps_script)],
        check=True,
    )

    out: list[tuple[str, str, str, Path, float]] = []
    for (sid, text, caption), wp in zip(SCENES, wav_paths):
        with wave.open(str(wp), "rb") as wf:
            dur = wf.getnframes() / float(wf.getframerate())
        out.append((sid, text, caption, wp, dur))
    return out


def _concat_wavs(wav_paths: list[Path], pad_sec: float, out_wav: Path) -> None:
    """Concatenate PCM WAV files with brief silence padding between segments."""
    with wave.open(str(wav_paths[0]), "rb") as w0:
        params = w0.getparams()
        silence_frames = int(params.framerate * pad_sec)
        silence_bytes = b"\x00" * (silence_frames * params.nchannels * params.sampwidth)

    with wave.open(str(out_wav), "wb") as out:
        out.setparams(params)
        for idx, wp in enumerate(wav_paths):
            with wave.open(str(wp), "rb") as wi:
                out.writeframes(wi.readframes(wi.getnframes()))
            if idx < len(wav_paths) - 1:
                out.writeframes(silence_bytes)


def _perform_scene_action(page: Page, sid: str, url: str) -> None:
    if sid == "01_opening":
        page.goto(url, wait_until="networkidle")
        page.wait_for_selector("h2:has-text('Project Meridian')", timeout=15000)
    elif sid == "02_revisions_equiv":
        page.locator("button.nav-btn:has-text('Revision Intelligence')").click()
        page.wait_for_selector("text=Side-by-Side Clause Alignment", timeout=5000)
    elif sid == "03_revisions_material":
        page.locator("select.select-input").nth(1).select_option("MATERIAL")
    elif sid == "04_ripple_focused":
        page.locator("button.nav-btn:has-text('Ripple Graph')").click()
        page.wait_for_selector("text=Procurement Dependency Ripple Graph", timeout=5000)
    elif sid == "05_ripple_preserved":
        page.locator("button:has-text('Full Graph')").click()
    elif sid == "06_evidence_drawer":
        page.locator("button.nav-btn:has-text('Project Overview')").click()
        page.wait_for_selector("text=Commitment Compliance Matrix", timeout=5000)
        page.locator("button:has-text('Verify')").first.click()
        page.wait_for_selector("text=Source Evidence Inspector", timeout=5000)
    elif sid == "07_unresolved_rfi":
        page.locator("button:has-text('Close')").click()
        page.locator("button.nav-btn:has-text('Human Review & RFIs')").click()
        page.wait_for_selector("text=Targeted RFI Drafts", timeout=5000)
    elif sid == "08_recovery_pareto":
        page.locator("button.nav-btn:has-text('Recovery Intelligence')").click()
        page.wait_for_selector("text=Cost vs. Delay Pareto Frontier", timeout=5000)
    elif sid == "09_schedule_gantt":
        page.locator("button.nav-btn:has-text('Schedule Intelligence')").click()
        page.wait_for_selector("text=Schedule Intelligence", timeout=5000)
    elif sid == "10_simulator":
        page.locator("button.nav-btn:has-text('Counterfactual Sim')").click()
        page.wait_for_selector("text=Hypothetical Counterfactual Simulator", timeout=5000)
        page.wait_for_timeout(1000)
        page.locator("button:has-text('Re-Run Recovery Optimizer')").click()
        page.wait_for_selector("text=HYPOTHETICAL SCENARIO", timeout=10000)
    elif sid == "11_certificate":
        page.locator("button.nav-btn:has-text('Project Overview')").click()
        page.wait_for_selector("text=Decision Certificate (PDF)", timeout=5000)
    elif sid == "12_mcp_console":
        page.locator("button.nav-btn:has-text('Agent & MCP Console')").click()
        page.wait_for_selector("text=Amber Orchestrator Simulator", timeout=5000)
    elif sid == "13_benchmarks":
        page.locator("button.nav-btn:has-text('Benchmark Lab')").click()
        page.wait_for_selector("text=Test A Change F1", timeout=5000)


def main() -> None:
    root = Path(__file__).resolve().parents[1]
    sub_dir = root / "submission"
    work_dir = sub_dir / "_tmp_narrated"
    if work_dir.exists():
        shutil.rmtree(work_dir)
    work_dir.mkdir(parents=True, exist_ok=True)

    pad_sec = 0.35
    segments = _synthesize_tts_segments(work_dir / "tts")
    total_audio_sec = sum(s[4] for s in segments) + pad_sec * (len(segments) - 1)
    assert total_audio_sec < 295.0, f"Narration exceeds 5-minute limit: {total_audio_sec:.1f}s"

    # Save voiceover script & SRT subtitles
    narration_lines = ["# SpecRipple Narrated Demonstration Script\n", f"Total Duration: {total_audio_sec:.1f}s\n\n"]
    srt_blocks: list[str] = []
    cursor = 0.0
    for idx, (sid, text, caption, _, dur) in enumerate(segments, start=1):
        start_s = cursor
        end_s = cursor + dur
        narration_lines.append(f"## {idx}. {caption} ({start_s:.1f}s - {end_s:.1f}s)\n{text}\n\n")
        srt_blocks.append(f"{idx}\n{_fmt_srt_time(start_s)} --> {_fmt_srt_time(end_s)}\n{text}\n")
        cursor = end_s + pad_sec

    (sub_dir / "VOICEOVER_NARRATION.txt").write_text("".join(narration_lines), encoding="utf-8")
    srt_path = sub_dir / "SpecRipple_Demo_Walkthrough.srt"
    srt_path.write_text("\n".join(srt_blocks), encoding="utf-8")

    full_wav = work_dir / "narration_full.wav"
    _concat_wavs([s[3] for s in segments], pad_sec=pad_sec, out_wav=full_wav)

    # Record synchronized Playwright walkthrough
    port = _free_port()
    config = uvicorn.Config(app, host="127.0.0.1", port=port, log_level="warning")
    server = uvicorn.Server(config)
    thread = threading.Thread(target=server.run, daemon=True)
    thread.start()
    url = f"http://127.0.0.1:{port}"

    vid_dir = work_dir / "video"
    vid_dir.mkdir(parents=True, exist_ok=True)
    try:
        for _ in range(100):
            if server.started:
                break
            time.sleep(0.1)
        assert server.started

        with sync_playwright() as p:
            browser = p.chromium.launch(headless=True)
            context = browser.new_context(
                viewport={"width": 1280, "height": 720},
                record_video_dir=str(vid_dir),
                record_video_size={"width": 1280, "height": 720},
            )
            page = context.new_page()
            rec_start = time.perf_counter()
            target_cum = 0.0
            for idx, (sid, _, _, _, dur) in enumerate(segments):
                _perform_scene_action(page, sid, url)
                target_cum += dur + (pad_sec if idx < len(segments) - 1 else 0.0)
                elapsed = time.perf_counter() - rec_start
                remain_ms = max(250, int((target_cum - elapsed) * 1000))
                page.wait_for_timeout(remain_ms)

            context.close()
            browser.close()

        webm_files = list(vid_dir.glob("*.webm"))
        assert webm_files, "Playwright video recording missing."
        mp4_out = sub_dir / "SpecRipple_Demo_Walkthrough.mp4"
        ffmpeg_exe = imageio_ffmpeg.get_ffmpeg_exe()
        subprocess.run(
            [
                ffmpeg_exe,
                "-y",
                "-i",
                str(webm_files[0]),
                "-i",
                str(full_wav),
                "-i",
                str(srt_path),
                "-map",
                "0:v:0",
                "-map",
                "1:a:0",
                "-map",
                "2:s:0",
                "-c:v",
                "libx264",
                "-pix_fmt",
                "yuv420p",
                "-c:a",
                "aac",
                "-b:a",
                "128k",
                "-c:s",
                "mov_text",
                "-shortest",
                "-movflags",
                "+faststart",
                str(mp4_out),
            ],
            check=True,
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
        )
        print(f"Generated narrated MP4 ({total_audio_sec:.1f}s): {mp4_out}")
    finally:
        shutil.rmtree(work_dir, ignore_errors=True)
        server.should_exit = True
        thread.join(timeout=5)


if __name__ == "__main__":
    main()

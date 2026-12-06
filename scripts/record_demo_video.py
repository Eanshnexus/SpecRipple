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

SCENES: list[tuple[str, str, str, str]] = [
    (
        "01_opening",
        "Welcome to SpecRipple — evidence-grounded procurement change intelligence for construction supply chains. "
        "In data center builds, switchgear is ordered months before engineering designs freeze. When an addendum "
        "raises short-circuit current rating (SCCR) from 50 kA to 65 kA, procurement teams cannot rely on a text "
        "diff. We need to know what breaks, what remains compliant, and how to recover.",
        "Welcome to Spec Ripple, evidence-grounded procurement change intelligence for construction supply chains. "
        "In data center builds, switchgear is ordered months before engineering designs freeze. When an addendum "
        "raises short-circuit current rating, S C C R, from 50 to 65 kiloamperes, procurement teams cannot rely on a "
        "text diff. We need to know what breaks, what remains compliant, and how to recover.",
        "Project Overview — Operational Briefing",
    ),
    (
        "02_revisions_equiv",
        "In Revision Intelligence, SpecRipple's Delta agent extracts clauses with exact page spans, aligns across "
        "reordered sections, and normalizes physical units via Pint. Rewrites like 480 V to 0.48 kV and 3,000 A to "
        "3.0 kA are filtered out cleanly as equivalent rewrites.",
        "In Revision Intelligence, Spec Ripple's Delta agent extracts clauses with exact page spans, aligns across "
        "reordered sections, and normalizes physical units via Pint. Rewrites like 480 volts to 0.48 kilovolts and "
        "3,000 amperes to 3.0 kiloamperes are filtered out cleanly as equivalent rewrites.",
        "Delta Intelligence — Unit Normalization",
    ),
    (
        "03_revisions_material",
        "Filtering down to Material Changes isolates three true engineering revisions: assembly SCCR raised to 65 kA, "
        "a coupled breaker interrupting rating change, and mandatory metering added via Engineering Addendum 01 "
        "using documented precedence rules.",
        "Filtering down to Material Changes isolates three true engineering revisions: assembly S C C R raised to "
        "65 kiloamperes, a coupled breaker interrupting rating change, and mandatory metering added via Engineering "
        "Addendum 01 using documented precedence rules.",
        "Delta Intelligence — Material Revisions & Precedence",
    ),
    (
        "04_ripple_focused",
        "Our Ripple Graph now opens directly on a focused causal trace for the violated commitment: ten nodes linking "
        "requirements, EQ-002, PO-2026-1002, submittal invalidation, delivery, installation, and commissioning "
        "energization—readable at a glance without full-graph clutter.",
        "Our Ripple Graph now opens directly on a focused causal trace for the violated commitment: ten nodes linking "
        "requirements, equipment E Q 002, purchase order 2026-1002, submittal invalidation, delivery, installation, "
        "and commissioning energization, readable at a glance without full-graph clutter.",
        "Ripple Graph — Focused Causal Trace (10 of 27 Nodes)",
    ),
    (
        "05_ripple_preserved",
        "Toggling to the Full Graph demonstrates selective preservation across all 27 nodes: PO-101 with certified "
        "80 kA switchgear stays SATISFIED cleanly, while PO-104 feeder breakers absorb admin submittal revalidation "
        "within 29 days of float.",
        "Toggling to the Full Graph demonstrates selective preservation across all 27 nodes: P O 101 with certified "
        "80 kiloampere switchgear stays SATISFIED cleanly, while P O 104 feeder breakers absorb admin submittal "
        "revalidation within 29 days of float.",
        "Ripple Graph — Full Graph & Selective Preservation",
    ),
    (
        "06_evidence_drawer",
        "Clicking Verify on any finding opens the Evidence Drawer powered by immutable byte-hashed DocumentSnapshots. "
        "It verifies the file's SHA-256 hash, page number, and exact verbatim quote on disk, invalidating "
        "immediately if even a single byte is altered.",
        "Clicking Verify on any finding opens the Evidence Drawer powered by immutable byte-hashed Document Snapshots. "
        "It verifies the file's SHA-256 hash, page number, and exact verbatim quote on disk, invalidating "
        "immediately if even a single byte is altered.",
        "Independent Evidence Verification (SHA-256)",
    ),
    (
        "07_unresolved_rfi",
        "In Human Review and RFIs, PO-103 omits its SCCR rating, and PO-105 cites a 65 kA breaker AIC rating "
        "without assembly SCCR—a classic NEC 110.10 trap. SpecRipple refuses to conflate AIC with SCCR, keeps both "
        "UNRESOLVED, and drafts targeted supplier RFIs.",
        "In Human Review and R F Is, P O 103 omits its S C C R rating, and P O 105 cites a 65 kiloampere breaker "
        "A I C rating without assembly S C C R, a classic NEC 110.10 trap. Spec Ripple refuses to conflate A I C with "
        "S C C R, keeps both UNRESOLVED, and drafts targeted supplier R F Is.",
        "Human Review — Safe Abstention & RFIs",
    ),
    (
        "08_recovery_pareto",
        "To resolve PO-102, Recovery Intelligence runs OR-Tools CP-SAT across procurement constraints and CPM "
        "precedence. It rejects an unapproved $12,000 safety waiver and over-budget charter, surfaces four "
        "Pareto plans separating direct cost from daily delay penalty, and marks readiness as conditional partial.",
        "To resolve P O 102, Recovery Intelligence runs OR-Tools C P SAT across procurement constraints and C P M "
        "precedence. It rejects an unapproved 12,000 dollar safety waiver and over-budget charter, surfaces four "
        "Pareto plans separating direct cost from daily delay penalty, and marks readiness as conditional partial.",
        "Recovery Intelligence — CP-SAT Pareto Frontier",
    ),
    (
        "09_schedule_gantt",
        "Schedule Intelligence compares baseline dates against the selected plan, showing the critical path moving "
        "through Hall B switchgear delivery while feeder breakers retain 29 days of float.",
        "Schedule Intelligence compares baseline dates against the selected plan, showing the critical path moving "
        "through Hall B switchgear delivery while feeder breakers retain 29 days of float.",
        "Schedule Intelligence — Critical Path & Float",
    ),
    (
        "10_simulator",
        "In the Counterfactual Simulator, managers test budget caps or option removals live against the real CP-SAT "
        "optimizer without altering production purchase orders.",
        "In the Counterfactual Simulator, managers test budget caps or option removals live against the real C P SAT "
        "optimizer without altering production purchase orders.",
        "Counterfactual Simulator — What-If Optimization",
    ),
    (
        "11_certificate",
        "From any run, SpecRipple exports a Procurement Change Decision Certificate in PDF and JSON documenting "
        "material changes, preserved POs, open RFIs, Pareto plans, SHA-256 hashes, and advisory disclaimers.",
        "From any run, Spec Ripple exports a Procurement Change Decision Certificate in P D F and JSON documenting "
        "material changes, preserved P Os, open R F Is, Pareto plans, SHA-256 hashes, and advisory disclaimers.",
        "Decision Certificate (PDF & JSON)",
    ),
    (
        "12_mcp_console",
        "In Agent & MCP Console, SpecRipple dynamically introspects all nine registered MCP tools for Kaya's Amber "
        "agent, backed by SQLite checkpoints and verified locally by our independent Amber stdio simulator.",
        "In Agent and M C P Console, Spec Ripple dynamically introspects all nine registered M C P tools for Kaya's "
        "Amber agent, backed by SQLite checkpoints and verified locally by our independent Amber simulator.",
        "Agent & MCP Console — 9 Live MCP Tools",
    ),
    (
        "13_benchmarks",
        "Finally, Benchmark Lab reports frozen results: 98.8% compliance accuracy with zero false compliance on our "
        "40-case final suite, 100% cross-domain Test B v2, 8 of 8 adversarial tests, 100% feasible CP-SAT across "
        "mixed and contention suites, and 520 commitments in 2.5 seconds cold, 0.36 seconds warm—completely offline.",
        "Finally, Benchmark Lab reports frozen results: 98.8 percent compliance accuracy with zero false compliance "
        "on our 40-case final suite, 100 percent cross-domain Test B v2, 8 of 8 adversarial tests, 100 percent "
        "feasible C P SAT across mixed and contention suites, and 520 commitments in 2.5 seconds cold, 0.36 seconds "
        "warm, completely offline. Thank you.",
        "Benchmark Lab — Final Verified Results",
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
        "$synth.Rate = 0",
    ]
    wav_paths: list[Path] = []
    for sid, _srt_text, spoken_text, _cap in SCENES:
        wp = tts_dir / f"{sid}.wav"
        wav_paths.append(wp)
        safe_txt = spoken_text.replace("—", ",").replace("–", " to ").replace('"', "'")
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
    for (sid, srt_text, _spoken, caption), wp in zip(SCENES, wav_paths):
        with wave.open(str(wp), "rb") as wf:
            dur = wf.getnframes() / float(wf.getframerate())
        out.append((sid, srt_text, caption, wp, dur))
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
        page.wait_for_selector("text=export_decision_certificate", timeout=5000)
    elif sid == "13_benchmarks":
        page.locator("button.nav-btn:has-text('Benchmark Lab')").click()
        page.wait_for_selector("text=Final Frozen Acc", timeout=5000)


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
    srt_path = sub_dir / "SpecRipple_Final_Demo.srt"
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
        mp4_out = sub_dir / "SpecRipple_Final_Demo.mp4"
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

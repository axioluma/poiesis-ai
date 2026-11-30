import argparse
import asyncio
import sys
from poiesis.app import PoiesisApp
from poiesis.config import settings
from poiesis.interfaces.repl import TextREPL


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Poiesis - Personal Execution Assistant")
    parser.add_argument("--text", action="store_true", help="Launch interactive text REPL interface")
    parser.add_argument("--api", action="store_true", help="Launch FastAPI server for Tauri Floating HUD client")
    parser.add_argument("--host", type=str, default="127.0.0.1", help="API server host (default: 127.0.0.1)")
    parser.add_argument("--port", type=int, default=8000, help="API server port (default: 8000)")
    parser.add_argument("--debug", action="store_true", help="Enable verbose debug logs and routing traces")
    parser.add_argument("--no-voice", action="store_true", help="Disable audio capture/playback")
    parser.add_argument("--no-barge-in", action="store_true", help="Disable barge-in to prevent echo feedback when using laptop speakers without headphones")
    parser.add_argument("--ptt", action="store_true", help="Enable Push-to-Talk mode (hold Spacebar to speak, release to send)")
    return parser.parse_args()


async def run_app(args: argparse.Namespace) -> None:
    app = PoiesisApp()

    if args.text:
        # Start database and LLM, but skip microphone in text mode
        await app.start(enable_voice=False)
        try:
            repl = TextREPL(
                handler=app.process_text,
                debug=args.debug,
                event_bus=app.event_bus,
                confirmation_manager=app.confirmation_manager,
            )
            await repl.run()
        finally:
            await app.shutdown()
        return

    # Default Voice Mode
    barge_in = False if args.no_barge_in else None
    ptt_active = True if args.ptt else getattr(app.settings, "PTT_MODE", False)

    print("=" * 55)
    print("  ✨ Poiesis Voice Assistant v0.1.0")
    if ptt_active:
        print("  🎙️  Push-to-Talk (PTT) Mode Active")
        print("  Hold [SPACEBAR] to talk, release to send immediately.")
    else:
        print("  Listening on microphone (16 kHz Silero VAD)...")
        if args.no_barge_in:
            print("  Speaker mode: Barge-in disabled (echo guard active)")
        else:
            print("  Headphones mode: Barge-in enabled (interruptible)")
    print("  Press Ctrl+C to stop.")
    print("=" * 55 + "\n")

    ptt_listener = None
    if ptt_active and not args.no_voice and sys.stdin.isatty():
        from poiesis.voice.ptt import TerminalPTTListener

        loop = asyncio.get_running_loop()

        def on_ptt_start() -> None:
            asyncio.run_coroutine_threadsafe(app.start_ptt_recording(), loop)

        def on_ptt_stop() -> None:
            asyncio.run_coroutine_threadsafe(app.stop_ptt_recording(), loop)

        ptt_listener = TerminalPTTListener(on_start=on_ptt_start, on_stop=on_ptt_stop)
        ptt_listener.start()

    await app.start(
        enable_voice=not args.no_voice,
        enable_barge_in=barge_in,
        debug=args.debug,
        ptt_mode=ptt_active,
    )
    try:
        # Keep process alive while voice pipeline runs
        while app.is_running:
            await asyncio.sleep(0.5)
    except (KeyboardInterrupt, asyncio.CancelledError):
        print("\nStopping Poiesis...")
    finally:
        if ptt_listener:
            try:
                ptt_listener.stop()
            except Exception:
                pass
        try:
            await asyncio.shield(app.shutdown())
        except (KeyboardInterrupt, asyncio.CancelledError, Exception):
            pass


def main() -> None:
    args = parse_args()
    if args.api:
        from poiesis.interfaces.api.server import run_server

        enable_voice = not args.no_voice
        barge_in = False if args.no_barge_in else None
        ptt_active = True if args.ptt else bool(getattr(settings, "PTT_MODE", False))
        mode_desc = "Voice Pipeline Active" if enable_voice else "Voice Disabled (Text-Only)"
        if ptt_active:
            mode_desc += " [PTT Mode]"
        print(f"✨ Launching Poiesis API Server on http://{args.host}:{args.port} [{mode_desc}]...")
        try:
            run_server(
                host=args.host,
                port=args.port,
                enable_voice=enable_voice,
                enable_barge_in=barge_in,
                debug=args.debug,
                ptt_mode=ptt_active,
            )
        except (KeyboardInterrupt, SystemExit):
            print("\n✨ Poiesis API Server stopped cleanly.")
        return

    try:
        asyncio.run(run_app(args))
    except KeyboardInterrupt:
        pass


if __name__ == "__main__":
    main()
"""
Terminal REPL (Read-Eval-Print-Loop) interface for text-based interaction and debugging.
Routes through the same agent and execution pipeline as voice.
"""
import asyncio
import sys
import time
from typing import Any, Callable, Coroutine, Optional
from uuid import uuid4
from poiesis.core.context import ExecutionContext
from poiesis.core.event_bus import EventBus
from poiesis.core.events import ConfirmationRequired
from poiesis.core.message import Message, Response, Role
from poiesis.observability.logging import get_logger
from poiesis.policy.confirmation_manager import ConfirmationManager

logger = get_logger("interfaces.repl")

HandlerType = Callable[[Message, ExecutionContext], Coroutine[Any, Any, Response]]


class TextREPL:
    """Interactive command-line interface for text-based operation and debugging."""

    def __init__(
        self,
        handler: Optional[HandlerType] = None,
        debug: bool = False,
        session_id: Optional[str] = None,
        event_bus: Optional[EventBus] = None,
        confirmation_manager: Optional[ConfirmationManager] = None,
    ) -> None:
        self.handler = handler
        self.debug = debug
        self.session_id = session_id or str(uuid4())
        self.event_bus = event_bus
        self.confirmation_manager = confirmation_manager

    async def _on_confirmation_required(self, event: ConfirmationRequired) -> None:
        """Prompt user interactively in the terminal when an action requires confirmation."""
        prompt_text = event.prompt or f"Are you sure you want to perform '{event.action}'?"
        print(f"\n⚠️  [CONFIRMATION REQUIRED] {prompt_text}")
        loop = asyncio.get_running_loop()
        try:
            user_choice = await loop.run_in_executor(None, input, "Confirm? [y/N]: ")
            confirmed = user_choice.strip().lower() in {"y", "yes", "true", "1"}
        except (EOFError, KeyboardInterrupt):
            confirmed = False

        if self.confirmation_manager:
            self.confirmation_manager.handle_verdict(
                request_id=event.request_id,
                confirmed=confirmed,
                response_text="Confirmed by user in terminal" if confirmed else "Cancelled by user in terminal",
            )

    async def run(self) -> None:
        """Start the interactive REPL terminal loop."""
        print("\n" + "=" * 50)
        print("  ✨ Poiesis Text Interface (REPL)")
        print(f"  Mode: {'DEBUG' if self.debug else 'STANDARD'}")
        print("  Type 'exit', 'quit', or Ctrl+C to stop.")
        print("=" * 50 + "\n")

        if self.event_bus and self.confirmation_manager:
            self.event_bus.subscribe(ConfirmationRequired, self._on_confirmation_required)

        try:
            while True:
                try:
                    # Use standard asyncio executor to avoid blocking on input()
                    loop = asyncio.get_running_loop()
                    user_input = await loop.run_in_executor(None, input, "You > ")
                    cleaned = user_input.strip()

                    if not cleaned:
                        continue

                    if cleaned.lower() in {"exit", "quit"}:
                        print("\n👋 Goodbye!")
                        break

                    # Execute interaction turn
                    await self.process_turn(cleaned)

                except (KeyboardInterrupt, EOFError):
                    print("\n👋 Session ended.")
                    break
                except Exception as exc:
                    print(f"\n❌ Error processing input: {exc}\n")
                    if self.debug:
                        logger.error("REPL turn failure", error=str(exc), exc_info=True)
        finally:
            if self.event_bus and self.confirmation_manager:
                self.event_bus.unsubscribe(ConfirmationRequired, self._on_confirmation_required)

    async def process_turn(self, text: str) -> Optional[Response]:
        """Process a single text input through execution context and handler."""
        ctx = ExecutionContext(session_id=self.session_id)

        if self.debug:
            print(f"\n[DEBUG] Request ID: {ctx.request_id}")
            print(f"[DEBUG] Active Agent: {ctx.current_agent} (Skin: {ctx.current_skin})")

        msg = Message(role=Role.USER, content=text)

        if not self.handler:
            # Standalone fallback output if full app router is not wired yet
            print(f"\nPoiesis > Echo: {text}\n")
            return None

        start_time = time.perf_counter()
        try:
            response = await self.handler(msg, ctx)
            elapsed_s = time.perf_counter() - start_time

            if self.debug and response.tool_calls:
                for tc in response.tool_calls:
                    print(f"[DEBUG] Tool Invocation: {tc.name}({tc.arguments})")

            if self.debug:
                print(f"[DEBUG] Time Taken: {elapsed_s:.2f}s ({elapsed_s * 1000:.0f} ms)")
                print(f"[DEBUG] Tokens: {ctx.total_tokens:,} total (Prompt: {ctx.prompt_tokens:,}, Completion: {ctx.completion_tokens:,})")

            if response:
                response.metadata["elapsed_s"] = elapsed_s
                response.metadata["prompt_tokens"] = ctx.prompt_tokens
                response.metadata["completion_tokens"] = ctx.completion_tokens
                response.metadata["total_tokens"] = ctx.total_tokens

            print(f"\n{response.agent_name.capitalize()} > {response.content}\n")
            return response

        except Exception as exc:
            elapsed_s = time.perf_counter() - start_time
            if self.debug:
                print(f"[DEBUG] Time Taken: {elapsed_s:.2f}s ({elapsed_s * 1000:.0f} ms)")
                print(f"[DEBUG] Tokens: {ctx.total_tokens:,} total (Prompt: {ctx.prompt_tokens:,}, Completion: {ctx.completion_tokens:,})")
            print(f"\n❌ Error: {exc}\n")
            raise

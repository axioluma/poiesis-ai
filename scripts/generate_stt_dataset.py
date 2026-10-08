"""
STT Utterance Dataset Generator for Poiesis STT Evaluation (TASK-2.1).
Generates 115 high-fidelity 16kHz mono WAV clips across diverse categories,
accents, noise conditions, and emotional tones, and produces manifest.json.
"""
import asyncio
import json
from pathlib import Path
import random
import edge_tts
import miniaudio
import numpy as np

UTTERANCES_DIR = Path(__file__).resolve().parent.parent / "tests" / "stt_harness" / "utterances"
MANIFEST_PATH = UTTERANCES_DIR / "manifest.json"

ITEMS = [
    # 1. Short Commands (ut001 - ut020)
    {"transcript": "Set a timer for five minutes", "category": "short_command", "voice": "en-US-JennyNeural", "emotion": "neutral"},
    {"transcript": "Mute the volume", "category": "short_command", "voice": "en-US-GuyNeural", "emotion": "neutral"},
    {"transcript": "Lower the volume by ten percent", "category": "short_command", "voice": "en-US-JennyNeural", "emotion": "neutral"},
    {"transcript": "Turn up the audio", "category": "short_command", "voice": "en-US-GuyNeural", "emotion": "neutral"},
    {"transcript": "Stop the playback", "category": "short_command", "voice": "en-US-AriaNeural", "emotion": "neutral"},
    {"transcript": "Pause the music", "category": "short_command", "voice": "en-US-JennyNeural", "emotion": "neutral"},
    {"transcript": "Resume playback", "category": "short_command", "voice": "en-US-GuyNeural", "emotion": "neutral"},
    {"transcript": "Check battery level", "category": "short_command", "voice": "en-US-JennyNeural", "emotion": "neutral"},
    {"transcript": "What is my battery status", "category": "short_command", "voice": "en-US-GuyNeural", "emotion": "neutral"},
    {"transcript": "Check WiFi connection", "category": "short_command", "voice": "en-US-AriaNeural", "emotion": "neutral"},
    {"transcript": "Take a screenshot now", "category": "short_command", "voice": "en-US-JennyNeural", "emotion": "neutral"},
    {"transcript": "Set brightness to eighty percent", "category": "short_command", "voice": "en-US-GuyNeural", "emotion": "neutral"},
    {"transcript": "Unmute the sound", "category": "short_command", "voice": "en-US-JennyNeural", "emotion": "neutral"},
    {"transcript": "Cancel the current timer", "category": "short_command", "voice": "en-US-GuyNeural", "emotion": "neutral"},
    {"transcript": "Stop timer", "category": "short_command", "voice": "en-US-AriaNeural", "emotion": "neutral"},
    {"transcript": "Yes schedule it", "category": "short_command", "voice": "en-US-JennyNeural", "emotion": "neutral"},
    {"transcript": "Confirm", "category": "short_command", "voice": "en-US-GuyNeural", "emotion": "neutral"},
    {"transcript": "Cancel that", "category": "short_command", "voice": "en-US-AriaNeural", "emotion": "neutral"},
    {"transcript": "Never mind", "category": "short_command", "voice": "en-US-JennyNeural", "emotion": "neutral"},
    {"transcript": "Who are you", "category": "short_command", "voice": "en-US-GuyNeural", "emotion": "neutral"},

    # 2. Medium Sentences (ut021 - ut045)
    {"transcript": "Schedule a meeting with Sarah tomorrow at three PM", "category": "medium_sentence", "voice": "en-US-JennyNeural", "emotion": "neutral"},
    {"transcript": "Find an open slot on Thursday afternoon for deep work", "category": "medium_sentence", "voice": "en-US-GuyNeural", "emotion": "neutral"},
    {"transcript": "Reschedule my team sync tomorrow to four PM", "category": "medium_sentence", "voice": "en-US-AriaNeural", "emotion": "neutral"},
    {"transcript": "Cancel my afternoon appointment with Dr Mehta", "category": "medium_sentence", "voice": "en-US-JennyNeural", "emotion": "neutral"},
    {"transcript": "What events do I have scheduled for this Friday", "category": "medium_sentence", "voice": "en-US-GuyNeural", "emotion": "neutral"},
    {"transcript": "Remind me to buy groceries tomorrow at ten AM", "category": "medium_sentence", "voice": "en-US-JennyNeural", "emotion": "neutral"},
    {"transcript": "Set a reminder to drink water in thirty minutes", "category": "medium_sentence", "voice": "en-US-AriaNeural", "emotion": "neutral"},
    {"transcript": "Postpone my medication reminder by fifteen minutes", "category": "medium_sentence", "voice": "en-US-GuyNeural", "emotion": "neutral"},
    {"transcript": "Add a high priority task to review the security architecture", "category": "medium_sentence", "voice": "en-US-JennyNeural", "emotion": "neutral"},
    {"transcript": "Mark the database migration task as completed", "category": "medium_sentence", "voice": "en-US-GuyNeural", "emotion": "neutral"},
    {"transcript": "Complete the quarterly financial audit task", "category": "medium_sentence", "voice": "en-US-AriaNeural", "emotion": "neutral"},
    {"transcript": "Check off the database migration task from my list", "category": "medium_sentence", "voice": "en-US-JennyNeural", "emotion": "neutral"},
    {"transcript": "Show me all high priority tasks due today", "category": "medium_sentence", "voice": "en-US-GuyNeural", "emotion": "neutral"},
    {"transcript": "Clear out all completed tasks from my to-do list", "category": "medium_sentence", "voice": "en-US-AriaNeural", "emotion": "neutral"},
    {"transcript": "Add cycling at six PM every day starting tomorrow", "category": "medium_sentence", "voice": "en-US-JennyNeural", "emotion": "neutral"},
    {"transcript": "Schedule daily meditation at seven AM on weekdays", "category": "medium_sentence", "voice": "en-US-GuyNeural", "emotion": "neutral"},
    {"transcript": "Pause my daily morning exercise routine", "category": "medium_sentence", "voice": "en-US-AriaNeural", "emotion": "neutral"},
    {"transcript": "Resume my evening reading routine", "category": "medium_sentence", "voice": "en-US-JennyNeural", "emotion": "neutral"},
    {"transcript": "Change my cycling routine time to seven PM", "category": "medium_sentence", "voice": "en-US-GuyNeural", "emotion": "neutral"},
    {"transcript": "Read the latest email from Rahul about the project", "category": "medium_sentence", "voice": "en-US-AriaNeural", "emotion": "neutral"},
    {"transcript": "Check if Sarah sent an email about the contract", "category": "medium_sentence", "voice": "en-US-JennyNeural", "emotion": "neutral"},
    {"transcript": "Draft an email to my professor asking for an assignment extension", "category": "medium_sentence", "voice": "en-US-GuyNeural", "emotion": "neutral"},
    {"transcript": "Reply to Rahul saying Friday at three PM works for me", "category": "medium_sentence", "voice": "en-US-AriaNeural", "emotion": "neutral"},
    {"transcript": "Send the drafted email to Professor Johnson", "category": "medium_sentence", "voice": "en-US-JennyNeural", "emotion": "neutral"},
    {"transcript": "Remember that my favorite drink is iced almond latte", "category": "medium_sentence", "voice": "en-US-GuyNeural", "emotion": "neutral"},

    # 3. Long Compound Requests (ut046 - ut060)
    {"transcript": "Send an email to John about the report and remind me to follow up in two days", "category": "long_compound", "voice": "en-US-JennyNeural", "emotion": "neutral"},
    {"transcript": "Schedule a design review tomorrow at two PM and invite Sarah and Alex", "category": "long_compound", "voice": "en-US-GuyNeural", "emotion": "neutral"},
    {"transcript": "Add a task to prepare the slide deck and set a reminder for tomorrow morning at nine", "category": "long_compound", "voice": "en-US-AriaNeural", "emotion": "neutral"},
    {"transcript": "Check my inbox for messages from the accounting team and read the most recent one", "category": "long_compound", "voice": "en-US-JennyNeural", "emotion": "neutral"},
    {"transcript": "Find two free hours tomorrow afternoon and book a deep work block for coding", "category": "long_compound", "voice": "en-US-GuyNeural", "emotion": "neutral"},
    {"transcript": "Mark the documentation task as finished and show me what else is left for today", "category": "long_compound", "voice": "en-US-AriaNeural", "emotion": "neutral"},
    {"transcript": "Postpone my afternoon sync to Friday and notify Rahul via email about the change", "category": "long_compound", "voice": "en-US-JennyNeural", "emotion": "neutral"},
    {"transcript": "Set the volume to forty percent, lower the brightness to sixty, and take a screenshot", "category": "long_compound", "voice": "en-US-GuyNeural", "emotion": "neutral"},
    {"transcript": "Create a recurring task to backup the server every Sunday evening at eleven PM", "category": "long_compound", "voice": "en-US-AriaNeural", "emotion": "neutral"},
    {"transcript": "Search my calendar for next week's client calls and summarize the agenda for each", "category": "long_compound", "voice": "en-US-JennyNeural", "emotion": "neutral"},
    {"transcript": "Draft a reply to the product manager explaining that the feature release is on schedule", "category": "long_compound", "voice": "en-US-GuyNeural", "emotion": "neutral"},
    {"transcript": "Add three subtasks for the project launch: testing, documentation, and customer deployment", "category": "long_compound", "voice": "en-US-AriaNeural", "emotion": "neutral"},
    {"transcript": "Update my preference to dark mode and remind me to review screen settings later", "category": "long_compound", "voice": "en-US-JennyNeural", "emotion": "neutral"},
    {"transcript": "Find the email from Priya regarding the budget proposal and reply that it is approved", "category": "long_compound", "voice": "en-US-GuyNeural", "emotion": "neutral"},
    {"transcript": "Clear all completed items from my task list and tell me how many open tasks remain", "category": "long_compound", "voice": "en-US-AriaNeural", "emotion": "neutral"},

    # 4. Edge Cases: Numbers, Proper Nouns, Acronyms, Technical Terms (ut061 - ut080)
    {"transcript": "Call plus one four one five five five five zero one nine nine", "category": "edge_case", "voice": "en-US-JennyNeural", "emotion": "neutral"},
    {"transcript": "Transfer five hundred and twenty five dollars to savings account number four eight two", "category": "edge_case", "voice": "en-US-GuyNeural", "emotion": "neutral"},
    {"transcript": "Send an email to alex dot smith at example dot com with subject status update", "category": "edge_case", "voice": "en-US-JennyNeural", "emotion": "neutral"},
    {"transcript": "Open github dot com slash aither project in the default browser", "category": "edge_case", "voice": "en-US-GuyNeural", "emotion": "neutral"},
    {"transcript": "Deploy the Kubernetes cluster to AWS using Terraform and Helm charts", "category": "edge_case", "voice": "en-US-AriaNeural", "emotion": "neutral"},
    {"transcript": "Run pytest with coverage on the poiesis repository and print the summary", "category": "edge_case", "voice": "en-US-JennyNeural", "emotion": "neutral"},
    {"transcript": "Check the SQLite database schema for the calendar events table columns", "category": "edge_case", "voice": "en-US-GuyNeural", "emotion": "neutral"},
    {"transcript": "Schedule a conference call with Priya, Xiao, and Alejandro on Wednesday", "category": "edge_case", "voice": "en-US-JennyNeural", "emotion": "neutral"},
    {"transcript": "Search email from Siobhan regarding the Q3 product roadmap milestone", "category": "edge_case", "voice": "en-US-GuyNeural", "emotion": "neutral"},
    {"transcript": "Verify that IPv6 is enabled on interface eth0 with MTU fifteen hundred", "category": "edge_case", "voice": "en-US-AriaNeural", "emotion": "neutral"},
    {"transcript": "Invoice number nine thousand four hundred and twelve is overdue by twenty three days", "category": "edge_case", "voice": "en-US-JennyNeural", "emotion": "neutral"},
    {"transcript": "My appointment is at suite seven hundred and thirty four on the twelfth floor", "category": "edge_case", "voice": "en-US-GuyNeural", "emotion": "neutral"},
    {"transcript": "Calculate sixty four multiplied by two hundred and fifty six", "category": "edge_case", "voice": "en-US-JennyNeural", "emotion": "neutral"},
    {"transcript": "Connect to PostgreSQL server at db dot internal dot corp port five four three two", "category": "edge_case", "voice": "en-US-GuyNeural", "emotion": "neutral"},
    {"transcript": "Look up flight AA one zero four departing from JFK to Heathrow at eight PM", "category": "edge_case", "voice": "en-US-AriaNeural", "emotion": "neutral"},
    {"transcript": "Set alarm for zero six hundred hours tomorrow morning", "category": "edge_case", "voice": "en-US-JennyNeural", "emotion": "neutral"},
    {"transcript": "Download dataset version two point four point one from Hugging Face hub", "category": "edge_case", "voice": "en-US-GuyNeural", "emotion": "neutral"},
    {"transcript": "Reboot the virtual machine with instance ID i dash zero a b c d twelve", "category": "edge_case", "voice": "en-US-JennyNeural", "emotion": "neutral"},
    {"transcript": "Remember my employee badge number is E X dash eight seven nine zero", "category": "edge_case", "voice": "en-US-GuyNeural", "emotion": "neutral"},
    {"transcript": "Add doctor's appointment on November twenty second at eleven thirty AM", "category": "edge_case", "voice": "en-US-AriaNeural", "emotion": "neutral"},

    # 5. Accented Speech: British, Indian, Australian English (ut081 - ut090)
    {"transcript": "Organise a team catch-up for Thursday morning please", "category": "accented_speech", "voice": "en-GB-RyanNeural", "emotion": "neutral"},
    {"transcript": "Could you please check my diary for tomorrow afternoon", "category": "accented_speech", "voice": "en-GB-SoniaNeural", "emotion": "neutral"},
    {"transcript": "Postpone the meeting by half an hour if everyone agrees", "category": "accented_speech", "voice": "en-GB-RyanNeural", "emotion": "neutral"},
    {"transcript": "Draft a quick note to the finance department about the expenditure", "category": "accented_speech", "voice": "en-GB-SoniaNeural", "emotion": "neutral"},
    {"transcript": "Kindly schedule a sync with the Bangalore team for five PM today", "category": "accented_speech", "voice": "en-IN-PrabhatNeural", "emotion": "neutral"},
    {"transcript": "Please remind me to submit the progress report before leaving office", "category": "accented_speech", "voice": "en-IN-NeerjaNeural", "emotion": "neutral"},
    {"transcript": "Did we receive any update from the client regarding the contract", "category": "accented_speech", "voice": "en-IN-PrabhatNeural", "emotion": "neutral"},
    {"transcript": "Add a reminder to call my mother at eight o'clock in the evening", "category": "accented_speech", "voice": "en-IN-NeerjaNeural", "emotion": "neutral"},
    {"transcript": "G'day, can you check what meetings I have lined up today", "category": "accented_speech", "voice": "en-AU-NatashaNeural", "emotion": "neutral"},
    {"transcript": "Set a reminder to grab a coffee before the presentation starts", "category": "accented_speech", "voice": "en-AU-NatashaNeural", "emotion": "neutral"},

    # 6. Noisy Audio Variants: Ambient Noise & Keystrokes (ut091 - ut100)
    {"transcript": "Set a timer for ten minutes while I finish this code", "category": "noisy_variant", "voice": "en-US-JennyNeural", "emotion": "neutral", "noise": "clicks"},
    {"transcript": "Turn down the volume please it is too loud in here", "category": "noisy_variant", "voice": "en-US-GuyNeural", "emotion": "neutral", "noise": "white"},
    {"transcript": "Schedule sync with engineering tomorrow at eleven", "category": "noisy_variant", "voice": "en-US-AriaNeural", "emotion": "neutral", "noise": "ambient"},
    {"transcript": "Create a task to buy groceries after work today", "category": "noisy_variant", "voice": "en-US-JennyNeural", "emotion": "neutral", "noise": "clicks"},
    {"transcript": "Check if there are any unread emails in my inbox", "category": "noisy_variant", "voice": "en-US-GuyNeural", "emotion": "neutral", "noise": "ambient"},
    {"transcript": "Mute the microphone right now", "category": "noisy_variant", "voice": "en-US-AriaNeural", "emotion": "neutral", "noise": "white"},
    {"transcript": "Add workout routine at six PM every Monday and Wednesday", "category": "noisy_variant", "voice": "en-US-JennyNeural", "emotion": "neutral", "noise": "clicks"},
    {"transcript": "What is the battery percentage on my device", "category": "noisy_variant", "voice": "en-US-GuyNeural", "emotion": "neutral", "noise": "ambient"},
    {"transcript": "Mark all pending items from yesterday as complete", "category": "noisy_variant", "voice": "en-US-AriaNeural", "emotion": "neutral", "noise": "white"},
    {"transcript": "Draft an email to Rahul regarding the sprint retrospective", "category": "noisy_variant", "voice": "en-US-JennyNeural", "emotion": "neutral", "noise": "clicks"},

    # 7. Emotionally Toned Clips: Frustrated, Rushed, Excited, Calm (ut101 - ut115)
    {"transcript": "I already told you to cancel that meeting", "category": "frustrated_command", "voice": "en-US-GuyNeural", "emotion": "frustrated", "pitch": "+15Hz", "rate": "+15%"},
    {"transcript": "Why is the volume still so loud after I asked you to lower it", "category": "frustrated_command", "voice": "en-US-AriaNeural", "emotion": "frustrated", "pitch": "+20Hz", "rate": "+20%"},
    {"transcript": "Stop doing that right now and listen to what I said", "category": "frustrated_command", "voice": "en-US-GuyNeural", "emotion": "frustrated", "pitch": "+15Hz", "rate": "+10%"},
    {"transcript": "This is the third time I am asking you to delete that task", "category": "frustrated_command", "voice": "en-US-AriaNeural", "emotion": "frustrated", "pitch": "+10Hz", "rate": "+15%"},
    {"transcript": "Quickly send an email to Rahul saying I am running late", "category": "rushed_command", "voice": "en-US-JennyNeural", "emotion": "rushed", "rate": "+30%"},
    {"transcript": "Hurry up and set a timer for two minutes before the water boils", "category": "rushed_command", "voice": "en-US-GuyNeural", "emotion": "rushed", "rate": "+35%"},
    {"transcript": "Fast forward ten seconds and mute the sound immediately", "category": "rushed_command", "voice": "en-US-AriaNeural", "emotion": "rushed", "rate": "+28%"},
    {"transcript": "Tell me what my next meeting is right now I have to jump on", "category": "rushed_command", "voice": "en-US-JennyNeural", "emotion": "rushed", "rate": "+30%"},
    {"transcript": "Great news the production deployment was completely successful", "category": "excited_command", "voice": "en-US-JennyNeural", "emotion": "excited", "pitch": "+25Hz", "rate": "+15%"},
    {"transcript": "Awesome job, book a celebration dinner for tonight at eight PM", "category": "excited_command", "voice": "en-US-GuyNeural", "emotion": "excited", "pitch": "+20Hz", "rate": "+10%"},
    {"transcript": "We finally closed the enterprise deal, add a celebration task", "category": "excited_command", "voice": "en-US-AriaNeural", "emotion": "excited", "pitch": "+25Hz", "rate": "+15%"},
    {"transcript": "Play some soothing ambient music please, I need to relax", "category": "calm_command", "voice": "en-US-JennyNeural", "emotion": "calm", "pitch": "-10Hz", "rate": "-20%"},
    {"transcript": "Take a deep breath and tell me my agenda for this quiet evening", "category": "calm_command", "voice": "en-US-GuyNeural", "emotion": "calm", "pitch": "-15Hz", "rate": "-25%"},
    {"transcript": "Show me my tasks for this weekend whenever you are ready", "category": "calm_command", "voice": "en-US-AriaNeural", "emotion": "calm", "pitch": "-10Hz", "rate": "-15%"},
    {"transcript": "Turn off all alarms and let me rest peacefully until tomorrow", "category": "calm_command", "voice": "en-US-GuyNeural", "emotion": "calm", "pitch": "-15Hz", "rate": "-20%"},
]


def add_audio_noise(samples_i16: np.ndarray, noise_type: str) -> np.ndarray:
    """Adds realistic acoustic noise to int16 samples without distorting speech."""
    samples = samples_i16.astype(np.float32)
    n = len(samples)
    if noise_type == "white":
        noise = np.random.normal(0, 300, n).astype(np.float32)
        mixed = samples + noise
    elif noise_type == "ambient":
        # Low frequency room rumble
        t = np.arange(n) / 16000.0
        rumble = 400.0 * np.sin(2 * np.pi * 60 * t) + 200.0 * np.sin(2 * np.pi * 120 * t)
        noise = rumble + np.random.normal(0, 150, n)
        mixed = samples + noise
    elif noise_type == "clicks":
        # Simulate intermittent mechanical keyboard clicks
        noise = np.random.normal(0, 100, n)
        num_clicks = max(1, int(n / 16000 * 3))
        for _ in range(num_clicks):
            pos = random.randint(1000, n - 2000)
            click_len = random.randint(200, 500)
            click = np.random.normal(0, 2500, click_len) * np.hanning(click_len)
            noise[pos : pos + click_len] += click
        mixed = samples + noise
    else:
        mixed = samples

    clipped = np.clip(mixed, -32768, 32767).astype(np.int16)
    return clipped


async def generate_single(index: int, item: dict) -> dict:
    clip_id = f"ut{index:03d}"
    filename = f"{clip_id}.wav"
    out_path = UTTERANCES_DIR / filename
    voice = item.get("voice", "en-US-JennyNeural")
    text = item["transcript"]

    # Check if already generated
    import wave
    if out_path.exists() and out_path.stat().st_size > 100:
        try:
            with wave.open(str(out_path), "rb") as wf:
                dur = round(wf.getnframes() / float(wf.getframerate()), 3)
            return {
                "id": clip_id,
                "file": filename,
                "transcript": text,
                "category": item["category"],
                "emotion_ground_truth": item["emotion"],
                "voice": voice,
                "duration_seconds": dur,
            }
        except Exception:
            pass

    pitch = item.get("pitch", "+0Hz")
    rate = item.get("rate", "+0%")

    for attempt in range(3):
        try:
            comm = edge_tts.Communicate(text=text, voice=voice, pitch=pitch, rate=rate)
            mp3_bytes = b""
            async for chunk in comm.stream():
                if chunk["type"] == "audio":
                    mp3_bytes += chunk["data"]

            decoded = miniaudio.decode(
                mp3_bytes,
                nchannels=1,
                sample_rate=16000,
                output_format=miniaudio.SampleFormat.SIGNED16,
            )
            samples_np = np.frombuffer(decoded.samples.tobytes(), dtype=np.int16)

            # Apply noise if specified
            if "noise" in item:
                samples_np = add_audio_noise(samples_np, item["noise"])

            # Write standard 16kHz mono 16-bit PCM WAV file
            with wave.open(str(out_path), "wb") as wf:
                wf.setnchannels(1)
                wf.setsampwidth(2)
                wf.setframerate(16000)
                wf.writeframes(samples_np.tobytes())

            duration_sec = round(len(samples_np) / 16000.0, 3)

            return {
                "id": clip_id,
                "file": filename,
                "transcript": text,
                "category": item["category"],
                "emotion_ground_truth": item["emotion"],
                "voice": voice,
                "duration_seconds": duration_sec,
            }
        except Exception as exc:
            if attempt == 2:
                raise
            await asyncio.sleep(1.0 * (attempt + 1))


async def main():
    UTTERANCES_DIR.mkdir(parents=True, exist_ok=True)
    manifest = []
    print(f"Generating {len(ITEMS)} STT utterance WAV files in {UTTERANCES_DIR}...")

    # Generate in batches of 5 to avoid connection flooding
    for i in range(0, len(ITEMS), 5):
        batch = ITEMS[i : i + 5]
        tasks = [generate_single(i + idx + 1, item) for idx, item in enumerate(batch)]
        results = await asyncio.gather(*tasks)
        manifest.extend(results)
        print(f"  Processed {min(i + 5, len(ITEMS))}/{len(ITEMS)} clips...")

    with open(MANIFEST_PATH, "w", encoding="utf-8") as f:
        json.dump(manifest, f, indent=2)

    print(f"\n✅ STT dataset generation complete!")
    print(f"  Total items: {len(manifest)}")
    print(f"  Manifest: {MANIFEST_PATH}")


if __name__ == "__main__":
    asyncio.run(main())

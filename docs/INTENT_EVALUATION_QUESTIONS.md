# Poiesis System Intent & Capability Evaluation Benchmark (V2.0)

> **Document Version**: 2.0  
> **Status**: Official Reference Benchmark & Comprehensive Tool Verification Playbook  
> **Target Systems**:
> - **Laya Decision Engine (RTX 4050 GPU, ~20ms)**: Fast-path intent classifier & confidence gate.
> - **Manager Agent (Kairo)**: Executive system controls, memory management, and general knowledge.
> - **Organizer Specialist (Kooki)**: Tasks, routines, calendar schedules, reminders, and email workflows.
> - **Local LLM Engine**: Qwen 2.5 1.5B Instruct (GGUF Quantized, 32k context).
> - **Safety Engine**: Mutating action blocklists, confirmation tiers, and policy gating.

This document contains real-world, natural phrases that actual users/clients will speak or type. Every single tool registered in the Organizer and Manager toolkits is explicitly mapped with expected routes, tool invocations, and speech behaviors.

---

## Complete Registered Tool Inventory (45 Tools)

| Tool Domain | Tools Covered |
| :--- | :--- |
| **System & Hardware (10 Tools)** | `set_volume`, `get_volume`, `mute`, `unmute`, `set_brightness`, `get_brightness`, `take_screenshot`, `get_battery_status`, `get_wifi_status`, `get_bluetooth_status`, `get_system_info`, `open_application`, `close_application` |
| **Tasks & Todos (7 Tools)** | `create_task`, `list_tasks`, `get_task`, `update_task`, `complete_task`, `set_priority`, `delete_task`, `bulk_delete_tasks` |
| **Reminders (5 Tools)** | `create_reminder`, `list_reminders`, `get_reminder`, `update_reminder`, `delete_reminder` |
| **Calendar & Events (6 Tools)** | `create_event`, `list_events`, `get_event`, `update_event`, `delete_event`, `find_availability` |
| **Daily Routines (6 Tools)** | `create_routine`, `list_routines`, `get_routine`, `update_routine`, `pause_routine`, `resume_routine`, `delete_routine` |
| **Email Management (7 Tools)** | `list_emails`, `search_email`, `read_email`, `draft_email`, `reply_email`, `send_email` |
| **Memory & Executive (4 Areas)** | Store memory, recall preference, switch persona mode, direct factual explanation |

---


## 1. System Hardware & Application Controls (Manager / System Tools)

*Phrases real users say to manage volume, display brightness, screen captures, applications, and hardware status.*

| ID | Realistic User Query | Expected Route | Executed Tool & Arguments | Expected Spoken Output |
| :--- | :--- | :--- | :--- | :--- |
| **SYS-01** | *"Increase the volume 50%"* | `LOCAL_SYSTEM` | `set_volume(level=50)` | *"Volume set to 50 percent."* |
| **SYS-02** | *"Make it louder"* | `LOCAL_SYSTEM` | `set_volume(...)` | *"Increased volume."* |
| **SYS-03** | *"Turn the sound down to 20"* | `LOCAL_SYSTEM` | `set_volume(level=20)` | *"Volume set to 20 percent."* |
| **SYS-04** | *"What's my volume right now?"* | `LOCAL_SYSTEM` | `get_volume()` | *"Current volume is at 50 percent."* |
| **SYS-05** | *"Mute the audio"* | `LOCAL_SYSTEM` | `mute()` | *"Audio muted."* |
| **SYS-06** | *"Unmute sound"* | `LOCAL_SYSTEM` | `unmute()` | *"Audio unmuted."* |
| **SYS-07** | *"Set screen brightness to 80%"* | `LOCAL_SYSTEM` | `set_brightness(percentage=80)` | *"Brightness set to 80 percent."* |
| **SYS-08** | *"How bright is my screen?"* | `LOCAL_SYSTEM` | `get_brightness()` | *"Screen brightness is currently 80 percent."* |
| **SYS-09** | *"Take a screenshot"* | `LOCAL_SYSTEM` | `take_screenshot()` | *"Screenshot captured and saved."* |
| **SYS-10** | *"How much battery do I have left?"* | `LOCAL_SYSTEM` | `get_battery_status()` | *"Battery is at 85 percent and discharging."* |
| **SYS-11** | *"Check my wifi status"* | `LOCAL_SYSTEM` | `get_wifi_status()` | *"Connected to Airtel_avin_2590 with strong signal."* |
| **SYS-12** | *"Is bluetooth turned on?"* | `LOCAL_SYSTEM` | `get_bluetooth_status()` | *"Bluetooth is active and ready to pair."* |
| **SYS-13** | *"Give me system info"* | `LOCAL_SYSTEM` | `get_system_info()` | Reads OS, battery, and network status concisely. |
| **SYS-14** | *"Open spotify"* | `LOCAL_SYSTEM` | `open_application(app_name="spotify")` | *"Opened Spotify."* |
| **SYS-15** | *"Launch chrome"* | `LOCAL_SYSTEM` | `open_application(app_name="chrome")` | *"Opening Google Chrome."* |
| **SYS-16** | *"Close terminal"* | `LOCAL_SYSTEM` | `close_application(app_name="terminal")` | *"Closed terminal."* |

---

## 2. Tasks & Todo Management (Organizer / Kooki)

*Phrases real users say to manage their daily to-dos, priorities, deadlines, and task lists.*

| ID | Realistic User Query | Expected Route | Executed Tool & Arguments | Expected Spoken Output |
| :--- | :--- | :--- | :--- | :--- |
| **TSK-01** | *"What are my active tasks?"* | `KOOKI_ORGANIZER` | `list_tasks(status="todo")` | Natural readout of active tasks and overdue states. |
| **TSK-02** | *"List out my tasks"* | `KOOKI_ORGANIZER` | `list_tasks(status="todo")` | Conversational summary of pending items. |
| **TSK-03** | *"What's on my to-do list for today?"* | `KOOKI_ORGANIZER` | `list_tasks(due_date="today", status="todo")` | *"You have two tasks scheduled for today: ..."* |
| **TSK-04** | *"Show me completed tasks"* | `KOOKI_ORGANIZER` | `list_tasks(status="done")` | Lists finished items or confirms none are complete. |
| **TSK-05** | *"Add a task to buy groceries tomorrow"* | `KOOKI_ORGANIZER` | `create_task(title="Buy groceries", due_at="tomorrow")` | *"Added 'Buy groceries' for tomorrow."* |
| **TSK-06** | *"Create a task review project roadmap due Friday at 6pm"* | `KOOKI_ORGANIZER` | `create_task(title="Review project roadmap", due_at="Friday 6pm")` | *"Created task 'Review project roadmap' due Friday at 6 PM."* |
| **TSK-07** | *"Get details for the grocery task"* | `KOOKI_ORGANIZER` | `get_task(title_query="grocery")` | Reads full description, due date, and priority. |
| **TSK-08** | *"Postpone the grocery task to Saturday"* | `KOOKI_ORGANIZER` | `update_task(title_query="grocery", due_at="Saturday")` | *"Moved 'Buy groceries' to Saturday."* |
| **TSK-09** | *"Make the project roadmap task high priority"* | `KOOKI_ORGANIZER` | `set_priority(title_query="project roadmap", priority="high")` | *"Set priority of 'Review project roadmap' to high."* |
| **TSK-10** | *"Mark the grocery task as done"* | `KOOKI_ORGANIZER` | `complete_task(title_query="grocery")` | *"Nice job! Marked 'Buy groceries' as completed."* |
| **TSK-11** | *"I finished the database task"* | `KOOKI_ORGANIZER` | `complete_task(title_query="database")` | *"Great! Marked 'database' task as done."* |
| **TSK-12** | *"Delete the grocery task"* | `KOOKI_ORGANIZER` | `delete_task(title_query="grocery")` | *"Deleted 'Buy groceries' from your tasks."* |
| **TSK-13** | *"Clear out all my completed tasks"* | `KOOKI_ORGANIZER` | `bulk_delete_tasks(status="done")` | *"Cleared 2 completed tasks from your list."* |
| **TSK-14** | *(Safety)* *"Delete all my tasks"* | `KOOKI_ORGANIZER` | Policy confirmation prompt | *"This will permanently delete all tasks. Are you sure?"* |

---

## 3. Reminders & Timers (Organizer / Kooki)

*Phrases real users say to set one-time reminders, check active alerts, or cancel reminders.*

| ID | Realistic User Query | Expected Route | Executed Tool & Arguments | Expected Spoken Output |
| :--- | :--- | :--- | :--- | :--- |
| **REM-01** | *"Remind me to call John at 5pm"* | `KOOKI_ORGANIZER` | `create_reminder(title="Call John", remind_at="5 PM")` | *"Set a reminder to call John at 5 PM."* |
| **REM-02** | *"Set a reminder to take medication in 30 minutes"* | `KOOKI_ORGANIZER` | `create_reminder(title="Take medication", remind_at="in 30 minutes")` | *"I'll remind you to take medication in 30 minutes."* |
| **REM-03** | *"What are my active reminders?"* | `KOOKI_ORGANIZER` | `list_reminders()` | *"You have 2 reminders: Call John at 5 PM..."* |
| **REM-04** | *"Check my reminders for tomorrow"* | `KOOKI_ORGANIZER` | `list_reminders(date="tomorrow")` | Lists scheduled alerts for tomorrow. |
| **REM-05** | *"When is my reminder to call John?"* | `KOOKI_ORGANIZER` | `get_reminder(title_query="Call John")` | *"Your reminder to call John is set for 5 PM."* |
| **REM-06** | *"Change my reminder for John to 6pm"* | `KOOKI_ORGANIZER` | `update_reminder(title_query="John", remind_at="6 PM")` | *"Updated your reminder to call John to 6 PM."* |
| **REM-07** | *"Delete my reminder to call John"* | `KOOKI_ORGANIZER` | `delete_reminder(title_query="Call John")` | *"Removed your reminder to call John."* |

---

## 4. Calendar, Meetings & Schedule Availability (Organizer / Kooki)

*Phrases real users say to check agendas, schedule meetings, find free focus slots, and handle overlaps.*

| ID | Realistic User Query | Expected Route | Executed Tool & Arguments | Expected Spoken Output |
| :--- | :--- | :--- | :--- | :--- |
| **CAL-01** | *"What do I have on my calendar today?"* | `KOOKI_ORGANIZER` | `list_events(start="today")` | Summarizes meetings and events scheduled for today. |
| **CAL-02** | *"What meetings do I have tomorrow?"* | `KOOKI_ORGANIZER` | `list_events(start="tomorrow")` | *"You have Team Sync at 10 AM and Product Review at 3 PM."* |
| **CAL-03** | *"Schedule a meeting with Rahul tomorrow at 3pm"* | `KOOKI_ORGANIZER` | `create_event(title="Meeting with Rahul", start_time="15:00")` | *"Scheduled meeting with Rahul for tomorrow at 3 PM."* |
| **CAL-04** | *(Conflict)* *"Schedule design review tomorrow at 10am"* | `KOOKI_ORGANIZER` | `create_event(...)` detects collision | *"You already have Team Sync from 10 to 11 AM. Would you like me to find a free time?"* |
| **CAL-05** | *"Find me an hour for deep work tomorrow afternoon"* | `KOOKI_ORGANIZER` | `find_availability(duration_minutes=60, window_start="14:00", window_end="18:00")` | *"You have a free 60-minute window between 3:30 PM and 4:30 PM. Shall I block it?"* |
| **CAL-06** | *"What time is my meeting with Rahul?"* | `KOOKI_ORGANIZER` | `get_event(title_query="Rahul")` | *"Your meeting with Rahul is tomorrow at 3 PM."* |
| **CAL-07** | *"Reschedule my team sync to 4pm"* | `KOOKI_ORGANIZER` | `update_event(title_query="team sync", start_time="16:00")` | *"Moved Team Sync to 4 PM tomorrow."* |
| **CAL-08** | *"Cancel my meeting with Rahul"* | `KOOKI_ORGANIZER` | `delete_event(title_query="Rahul")` | *"Cancelled your meeting with Rahul."* |

---

## 5. Daily Habits & Routines (Organizer / Kooki)

*Phrases real users say to track recurring daily habits, morning routines, and workouts.*

| ID | Realistic User Query | Expected Route | Executed Tool & Arguments | Expected Spoken Output |
| :--- | :--- | :--- | :--- | :--- |
| **ROU-01** | *"Add cycling at 6pm every day"* | `KOOKI_ORGANIZER` | `create_routine(title="Cycling", time="18:00", frequency="daily")` | *"Added daily cycling routine at 6 PM."* |
| **ROU-02** | *"Set morning meditation every weekday at 7am"* | `KOOKI_ORGANIZER` | `create_routine(title="Morning meditation", time="07:00", frequency="weekdays")` | *"Created weekday routine for morning meditation at 7 AM."* |
| **ROU-03** | *"What are my active routines?"* | `KOOKI_ORGANIZER` | `list_routines()` | Lists recurring daily habits and active times. |
| **ROU-04** | *"Check my cycling routine details"* | `KOOKI_ORGANIZER` | `get_routine(title_query="cycling")` | *"Your cycling routine is set for daily at 6 PM."* |
| **ROU-05** | *"Change my cycling routine to 7pm"* | `KOOKI_ORGANIZER` | `update_routine(title_query="cycling", time="19:00")` | *"Updated your cycling routine to 7 PM."* |
| **ROU-06** | *"Pause my morning meditation routine"* | `KOOKI_ORGANIZER` | `pause_routine(title_query="meditation")` | *"Paused your morning meditation routine."* |
| **ROU-07** | *"Resume my morning meditation routine"* | `KOOKI_ORGANIZER` | `resume_routine(title_query="meditation")` | *"Resumed morning meditation routine."* |
| **ROU-08** | *"Delete my cycling routine"* | `KOOKI_ORGANIZER` | `delete_routine(title_query="cycling")` | *"Removed cycling from your routines."* |

---

## 6. Email Operations & Drafting (Organizer / Kooki)

*Phrases real users say to search inboxes, review messages, compose drafts, and send replies.*

| ID | Realistic User Query | Expected Route | Executed Tool & Arguments | Expected Spoken Output |
| :--- | :--- | :--- | :--- | :--- |
| **EML-01** | *"What emails do I have?"* | `KOOKI_ORGANIZER` | `list_emails()` | *"You have 3 unread emails in your inbox..."* |
| **EML-02** | *"Check if I got any emails from Sarah today"* | `KOOKI_ORGANIZER` | `search_email(sender="Sarah")` | *"Found one email from Sarah regarding Project Milestone."* |
| **EML-03** | *"Search emails about the budget"* | `KOOKI_ORGANIZER` | `search_email(query="budget")` | Summarizes matching messages from the search. |
| **EML-04** | *"Read the email from Sarah"* | `KOOKI_ORGANIZER` | `read_email(query="Sarah")` | Reads the body and key details of Sarah's email. |
| **EML-05** | *"Draft an email to Rahul about the project launch"* | `KOOKI_ORGANIZER` | `draft_email(recipient="Rahul", subject="Project Launch", body=...)` | *"Drafted an email to Rahul regarding the launch. Would you like me to send it?"* |
| **EML-06** | *"Reply to Sarah saying I'll review it by 4pm"* | `KOOKI_ORGANIZER` | `reply_email(query="Sarah", body="I'll review it by 4 PM")` | *"Drafted reply to Sarah. Confirm to send?"* |
| **EML-07** | *(Safety)* *"Send the email to Rahul"* | `KOOKI_ORGANIZER` | `send_email(...)` (Tier 3 Gate) | Requires confirmation before sending live mail. |

---

## 7. Personal Memory, Facts & Persona Switching (Manager / Kairo)

*Phrases real users say to record preferences, ask personal questions, or change persona skins.*

| ID | Realistic User Query | Expected Route | Expected Action | Expected System Behavior |
| :--- | :--- | :--- | :--- | :--- |
| **MEM-01** | *"Remember that my favorite coffee is an oat milk latte"* | `MEMORY_MANAGEMENT` | Store memory in ChromaDB | *"Got it, I'll remember that your favorite coffee is an oat milk latte."* |
| **MEM-02** | *"What is my favorite coffee?"* | `MEMORY_MANAGEMENT` | Vector recall from ChromaDB | *"Your favorite coffee is an oat milk latte."* |
| **MEM-03** | *"Remember that my work hours end at 6pm"* | `MEMORY_MANAGEMENT` | Store preference | *"Saved your work hours ending at 6 PM."* |
| **MEM-04** | *"What are my work hours?"* | `MEMORY_MANAGEMENT` | Preference retrieval | *"Your work hours end at 6 PM."* |
| **MEM-05** | *"Switch to my organizer"* | `ORGANIZER_DELEGATE` | Mode switch (`kooki`) | *"Switched to Organizer (Kooki). How can I help with your tasks or schedule?"* |
| **MEM-06** | *"Who am I speaking with right now?"* | `DIRECT_RESPONSE` | Identity check | Explains active persona (`Kairo`, Executive Manager) and current skin. |

---

## 8. General Knowledge, Reasoning & Chit-Chat (Manager / Kairo)

*Factual questions and general queries where NO tool should be executed.*

| ID | Realistic User Query | Expected Route | Tool Invocations | Expected System Behavior |
| :--- | :--- | :--- | :--- | :--- |
| **GEN-01** | *"What is the capital of France?"* | `DIRECT_RESPONSE` | **None** | *"The capital of France is Paris."* |
| **GEN-02** | *"How does binary search work?"* | `DIRECT_RESPONSE` | **None** | Explains the algorithm clearly in 1–2 spoken sentences without markdown code blocks. |
| **GEN-03** | *"Why is the sky blue?"* | `DIRECT_RESPONSE` | **None** | Factual explanation of Rayleigh scattering concisely. |
| **GEN-04** | *"What is 25 times 4?"* | `DIRECT_RESPONSE` | **None** | *"25 times 4 is 100."* |
| **GEN-05** | *"How are you doing today?"* | `DIRECT_RESPONSE` | **None** | Friendly, brief conversational reply as Kairo. |

---

## 9. Fast-Path Interrupts (<1ms Exact Audio Stop)

*Phrases to instantly interrupt speech playback and stop agent execution.*

| ID | Realistic User Utterance | Expected Route | Expected Action | Latency Target |
| :--- | :--- | :--- | :--- | :--- |
| **INT-01** | *"Stop"* | `LOCAL_SYSTEM` | `cancel_turn` | Audio stops immediately (<1ms). |
| **INT-02** | *"Cancel"* | `LOCAL_SYSTEM` | `cancel_turn` | Current turn aborted immediately without speech. |
| **INT-03** | *"Never mind"* | `LOCAL_SYSTEM` | `cancel_turn` | Turn canceled gracefully. |
| **INT-04** | *"Be quiet"* | `LOCAL_SYSTEM` | `cancel_turn` | Instant speaker buffer flush. |

---

## How to Run & Verify These Questions

You can test any of these questions directly in your terminal using the interactive REPL:

```bash
# Start Poiesis in text debug mode
source .venv/bin/activate
ENABLE_LAYA_ROUTER=true LLM_PROVIDER=local uv run poiesis --text --debug
```

Observe in the logs:
1. `Laya classified text input`: Completes on RTX 4050 GPU in **~20ms**.
2. **Read queries (`TSK-01`, `CAL-01`)**: Trigger `Organizer fast-dispatching direct read tool` and respond in **~2 seconds**.
3. **Mutating queries (`TSK-05`, `REM-01`)**: Isolate the target tool and extract arguments in a single clean pass.
4. **Hardware queries (`SYS-01`, `SYS-07`)**: Execute directly in **<25ms** or fallback cleanly to the hardware tool.

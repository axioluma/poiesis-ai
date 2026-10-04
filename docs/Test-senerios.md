# User Type 1: Developer/Technical Power User (Initial Target)
## Scenario 1: "Morning Code Sprint Setup" — Full Voice-Driven Workflow
Preconditions: Poiesis running in Balanced mode, user at desk with IDE open, calendar has 2 meetings (10am standup, 2pm design review), existing tasks include "Refactor auth module" (high priority, due today), "Write tests for payment service" (medium, due Friday).
Journey:
 1. Wake & Context Load — User says "Good morning Kairo." Manager responds with today's agenda: "Good morning. You have standup at 10, design review at 2. Your high-priority task 'Refactor auth module' is due today. Want me to block time for it?"
 2. Time Blocking — User: "Yes, find me 2 hours before standup." Organizer (Kooki) checks calendar, finds 8-10am free, creates "Deep work: Auth refactor" event, confirms: "Blocked 8-10am for auth refactor. Moved your routine 'Morning code review' to 7:30am."
 3. Task Breakdown — User: "Break the auth refactor into smaller tasks." Organizer creates subtasks: "Extract token validation," "Update middleware," "Add integration tests," "Update docs" — all linked to parent task.
 4. Routine Activation — User: "Start my coding routine." Organizer resumes "Daily coding routine" (recurring: focus mode on, notifications off, open VS Code, play lo-fi playlist via system tool).
 5. Mid-Sprint Capture — While coding, user says "Remind me to push the branch before lunch." Organizer creates reminder for 12pm: "Push auth-refactor branch."
 6. Email Triage — User: "Any emails from the security team?" Organizer searches email, finds 2 unread: "Security audit schedule" and "OAuth scope review." Reads summaries aloud.
 7. Draft Response — User: "Draft a reply to the OAuth email saying I'll review by EOD." Organizer drafts email, shows preview in HUD, user confirms "Send it."
 8. Context Switch — User gets Slack notification (external). Says "Pause routine." Organizer pauses routine, turns notifications back on.
 9. Standup Prep — At 9:50am, scheduler triggers notification: "Standup in 10 minutes. Your update: Auth refactor — extracted token validation, working on middleware now."
10. Post-Standup — User: "Move the design review prep to after lunch." Organizer reschedules, finds 1-2pm slot, confirms.
11. End of Day Wrap — User: "What did I complete today?" Manager queries memory, responds: "Completed: Extract token validation, Update middleware. In progress: Add integration tests. Pushed branch at 12:05pm. Email sent to security team."
Validation Points: Voice latency <800ms TTFA, barge-in works during TTS, memory retrieval accurate, calendar conflicts detected, email draft/preview/send flow, routine pause/resume, scheduler notifications timely, privacy mode respected (no cloud LLM for simple queries).

## Scenario 2: "Debugging Session with Computer Control" — System Tools + Memory + Specialist Mode
Preconditions: User debugging a failing CI pipeline, needs to check logs, adjust system settings, reference past solutions.
Journey:
 1. Enter Specialist Mode — User: "I want to talk to my Organizer." Manager transfers: "Kooki here. How can I help with your debugging session?"
 2. System Diagnostics — User: "Check battery and CPU temp." Organizer calls system tools: "Battery at 78%, CPU 62°C. Fan running at 3400 RPM."
 3. Volume/Environment — User: "Lower volume to 30% and turn on do-not-disturb." Organizer executes system tools, confirms.
 4. Memory Retrieval — User: "Last time I had this Docker build failure, what was the fix?" Organizer queries memory service → finds "Docker build OOM fix: increase shared memory with --shm-size=2g" from 3 weeks ago. Reads it aloud.
 5. Apply Fix — User: "Create a task to apply that fix to the CI config." Organizer creates task "Fix CI Docker OOM: add --shm-size=2g" with high priority, due today.
 6. Screenshot Evidence — User: "Take a screenshot of the error for the ticket." Organizer captures screenshot, saves to ~/Poiesis/screenshots/, returns path.
 7. Calendar Check — User: "When's my next meeting?" Organizer: "Design review at 2pm, 30 minutes. You have 2.5 hours."
 8. Exit Specialist Mode — User: "Back to Manager." Manager resumes: "Back with you. Need anything else?"
 9. Proactive Deadline — At 1:45pm, scheduler: "Design review in 15 minutes. Your task 'Fix CI Docker OOM' is still in progress. Want me to move it to tomorrow?"
10. Decision — User: "Yes, move it to tomorrow morning." Organizer reschedules, updates priority.
Validation Points: Explicit specialist mode entry/exit, system tools (volume, battery, screenshot, DND), memory search/retrieval accuracy, task creation with context, scheduler proactive notification, cross-agent handoff seamless.

# User Type 2: Student/Researcher (Future Target)
Scenario 1: "Thesis Writing Day" — Planning + Routines + Email + Memory
Preconditions: Graduate student, thesis due in 3 weeks, classes Mon/Wed/Fri 10am-12pm, part-time job Tue/Thu 6-10pm. Existing routines: "Morning writing" (daily 8-10am), "Literature review" (Tue/Thu 2-4pm). Privacy mode enabled (local-only).
Journey:
 1. Daily Planning — User: "Plan my Thursday." Organizer reads calendar, tasks, routines. Responds: "Thursday: Class 10-12, Literature review routine 2-4, Work 6-10. Free blocks: 8-10am (writing), 12-2pm (lunch/break), 4-6pm (buffer). Suggest using 12-2 for advisor email and 4-5 for figure prep."
 2. Advisor Email — User: "Draft email to Professor Chen asking for feedback on chapter 3 by Monday." Organizer drafts formal email, includes chapter 3 attachment reference. User reviews in HUD, says "Send."
 3. Writing Routine Start — At 8am, scheduler triggers: "Morning writing routine starting. Opening your thesis folder." Organizer opens VS Code at thesis directory, plays focus music (system tool).
 4. Capture Insight — While writing, user says "Note: Need to restructure section 3.2 to lead with the new framework." Organizer creates task "Restructure 3.2: lead with new framework" linked to thesis project, adds to today's writing block.
 5. Literature Search Prep — User: "For my 2pm literature review, find papers on transformer interpretability from 2023-2024." Organizer creates task "Lit review: Transformer interpretability 2023-2024" with subtasks for each database (arXiv, ACL, NeurIPS).
 6. Routine Execution — At 2pm, scheduler: "Literature review routine starting." Organizer opens Zotero, browser to Google Scholar (Level B computer control planned for v1.5 — for MVP, opens approved apps only).
 7. Memory Store — User finds key paper: "Store this: 'Wang et al. 2024 — attention head pruning reduces hallucination by 15%'." Organizer stores in memory under "Project Knowledge > Thesis > Interpretability" with vector embedding.
 8. Break Reminder — At 3:30pm, scheduler: "15 minutes left in literature review. Want a 10-minute break before work?"
 9. Evening Wrap — User: "Summarize today's thesis progress." Manager queries memory + tasks: "Wrote 1,200 words in chapter 3. Created restructure task for 3.2. Sent advisor email. Found 3 relevant papers for lit review. Stored Wang 2024 finding in memory."
10. Next Day Prep — User: "Set up tomorrow's writing focus." Organizer: "Friday: Class 10-12, free 8-10 and 12-6. Suggest 8-10 writing (continue ch 3), 12-2 figure prep, 2-4 restructure 3.2. Set routine?"
Validation Points: Privacy mode (local LLM only), routine scheduling around fixed commitments, email draft/send, memory store/retrieve with project context, scheduler proactive break suggestions, daily summary from memory, multi-day planning.
Scenario 2: "Exam Prep + Part-Time Job Balance" — Reminders + Calendar Conflicts + System Tools
Preconditions: Finals week in 5 days. Exams: Mon (ML), Wed (Systems), Fri (Networks). Job shifts: Tue 6-10pm, Thu 6-10pm. Study routines: "ML review" (daily 9-11am), "Systems review" (daily 2-4pm). Intelligence mode for complex planning.
Journey:
 1. Conflict Detection — User: "I need to shift Tuesday's ML review because of a group project meeting at 10am." Organizer checks: ML review routine at 9-11am, group meeting at 10am. Detects conflict. Proposes: "Move ML review to 7-9am or 11am-1pm?"
 2. User Decision — User: "7-9am." Organizer updates routine recurrence, confirms: "ML review moved to 7-9am Tuesdays. This week only or permanent?"
 3. Permanent Change — User: "Permanent." Organizer updates routine schedule.
 4. Exam Countdown — User: "Set reminders for each exam: 1 week, 3 days, 1 day before." Organizer creates recurring reminders: ML exam (Mon) — reminders Sun, Thu, Sun; Systems (Wed) — reminders Wed, Sun, Tue; Networks (Fri) — reminders Fri, Tue, Thu.
 5. Job Shift Reminder — User: "Remind me 30 mins before each job shift to prep materials." Organizer creates recurring reminders for Tue/Thu 5:30pm.
 6. Study Session — At 9am Tuesday, scheduler: "ML review starting. Want me to open your ML notes?" User: "Yes." Organizer opens Obsidian to ML folder.
 7. Barge-In During Study — Organizer speaking summary of today's ML topics. User interrupts: "Stop. Create task: Review gradient descent proofs." Organizer stops TTS instantly, creates task, confirms.
 8. System Check Before Job — At 5:25pm, scheduler reminder: "Job shift in 30 minutes." User: "Check battery and Wi-Fi." Organizer: "Battery 45%, Wi-Fi connected. Consider charger."
 9. Post-Shift Wind Down — User returns at 10:15pm: "Quick summary of tomorrow." Manager: "Tomorrow: ML review 7-9am, class 10-12, Systems review 2-4pm, free 4-6pm. ML exam in 4 days. Systems in 6 days."
10. Sleep Routine — User: "Set alarm for 6:30am and enable do-not-disturb." Organizer creates one-time reminder for 6:30am, enables DND via system tool.
Validation Points: Routine conflict detection/resolution, multi-exam reminder scheduling, job shift reminders, barge-in interruption handling, system tools (battery/Wi-Fi/DND), cross-day planning, memory-aware summary.
# User Type 3: Entrepreneur/Founder (Future Target)
## Scenario 1: "Investor Pitch Prep Week" — Multi-Project Planning + Email + Calendar + Proactive
Preconditions: Series A fundraising. 5 investor meetings this week (Mon 2pm, Tue 10am, Wed 3pm, Thu 11am, Fri 1pm). Projects: "Pitch deck v3," "Financial model," "Data room," "Reference calls." Intelligence mode for complex reasoning.
Journey:
 1. Weekly Overview — Monday 7am: "Plan my fundraising week." Organizer reads calendar, tasks, projects. Responds with optimized schedule: "Mon: Pitch deck final review 9-11, Investor A 2pm. Tue: Financial model stress-test 8-9:30, Investor B 10am. Wed: Data room audit 9-11, Investor C 3pm. Thu: Reference call prep 8-9:30, Investor D 11am. Fri: Buffer 9-12, Investor E 1pm. Weekends free for recovery."
 2. Pitch Deck Task — User: "Create task: Finalize pitch deck v3 — incorporate new TAM numbers, update traction slide, fix typo on slide 7." Organizer creates task with 3 subtasks, high priority, due today 11am.
 3. Email Investor — User: "Email Investor A confirming 2pm tomorrow, attach deck v3." Organizer drafts, attaches latest deck from memory/project files, sends.
 4. Financial Model Deep Work — User: "Block 2 hours tomorrow morning for financial model." Organizer finds 8-10am free, creates "Financial model stress-test" event.
 5. Proactive Conflict — At 11am Monday, scheduler: "Pitch deck task due in 1 hour. You're 60% complete on subtasks. Want me to move Investor A prep to 12-1pm?"
 6. User Adjusts — User: "Yes, and send Investor A a note I'll send updated deck by 1pm." Organizer reschedules prep, drafts/sends email.
 7. Data Room Audit — Wednesday 9am: "Starting data room audit routine." Organizer opens Google Drive data room folder, Notion checklist.
 8. Capture During Audit — User: "Note: Cap table needs update — new option grant not reflected." Organizer creates task "Update cap table: add Q1 option grant" linked to Data Room project, high priority.
 9. Reference Call Prep — Thursday 8am: User: "Give me a 2-minute brief on Investor D." Manager queries memory: "Investor D — Partner at VentureFund X, led Series A for CompetitorY, focuses on B2B SaaS metrics, asked about CAC/LTV last time. Portfolio: 3 AI companies."
10. Post-Meeting Capture — After each meeting, user says: "Log: Investor A liked traction, concerned about churn. Next step: Send cohort analysis by Friday." Organizer creates task "Send cohort analysis to Investor A" due Friday, links to Investor A project.
11. Weekly Wrap — Friday 4pm: "Summarize fundraising week." Manager: "5 meetings completed. 12 follow-up tasks created. Deck v3 sent to 3 investors. Cap table update pending. Financial model stress-tested. Next week: 3 partner meetings scheduled."
Validation Points: Multi-project calendar optimization, email with attachments from memory, proactive deadline conflict detection, investor context from memory, post-meeting logging, weekly summary aggregation, intelligence mode for complex reasoning.

## Scenario 2: "Team Management + Operations" — Routines + Email + System Controls + Memory
Preconditions: 12-person team. Daily standup 9:30am. Weekly 1:1s (Mon 2pm, Tue 11am, Wed 4pm). Slack/email heavy. Needs to stay on top of approvals, hiring, metrics.
Journey:
 1. Morning Routine — User: "Start my founder routine." Organizer resumes "Founder morning routine": opens Superhuman, Linear, Notion dashboard, plays news briefing (system tool: open approved apps).
 2. Email Triage — User: "Any urgent emails?" Organizer searches: "3 urgent: Board update request, Candidate offer acceptance, AWS bill alert." Reads each summary.
 3. Board Update — User: "Draft board update: revenue $2.1M ARR, churn 3%, hiring 2 engineers, runway 18 months." Organizer drafts in user's voice (memory: prefers concise, metric-led), shows preview, sends.
 4. Candidate Offer — User: "Accept candidate offer for senior engineer, start date July 14." Organizer drafts acceptance email, CCs HR, sends.
 5. AWS Bill — User: "Create task: Review AWS bill with CTO Thursday." Organizer creates task, checks calendar — Thursday 4pm has 1:1, proposes 3pm or 5pm.
 6. Standup Prep — At 9:20am, scheduler: "Standup in 10 minutes. Your update: Board update sent, candidate accepted, AWS review Thursday 3pm."
 7. 1:1 Context — Before Mon 2pm 1:1, scheduler: "1:1 with Sarah in 15 mins. Last time: discussed promotion path, she's leading API redesign. Memory: prefers written feedback."
 8. During 1:1 — User: "Note: Sarah ready for senior promo, prepare packet by Friday." Organizer creates task "Prepare Sarah promo packet" due Friday, adds subtasks: "Gather peer feedback," "Compile metrics," "Write narrative."
 9. System Control — User: "Mute notifications for deep work until 5pm." Organizer enables DND, sets volume to 10%.
10. End of Day — User: "What's pending for tomorrow?" Manager: "Tomorrow: 1:1 with Mike 11am, 1:1 with Priya 4pm, AWS review 3pm, promo packet due Friday. 3 unread board emails. Candidate start date confirmation needed."
Validation Points: Founder routine with multi-app launch, email triage/summarization, draft in user voice (memory), calendar-aware task scheduling, proactive 1:1 context from memory, in-meeting note capture, system DND/volume, next-day preview.
# User Type 4: Freelancer/Creator (Future Target)
## Scenario 1: "Client Project Delivery Sprint" — Tasks + Calendar + Email + Invoicing Prep
Preconditions: 3 active clients. Client A: Website redesign (due Friday). Client B: Brand identity (due next Wed). Client C: Monthly retainer (ongoing). Routines: "Client work blocks" (Mon/Wed/Fri 9-12, Tue/Thu 1-4). Balanced mode.
Journey:
 1. Project Status Check — Monday 8:30am: "Status on all client projects." Organizer: "Client A: 3/5 tasks done — homepage, about page, contact form pending. Due Friday. Client B: Logo concepts delivered, waiting feedback. Client C: This week's blog post drafted, needs review."
 2. Prioritize Today — User: "Focus on Client A homepage today. Block 9-12 and 1-3." Organizer checks calendar — 9-12 free, 1-3 has dentist at 2pm. Proposes: "9-12 and 3-5 instead?"
 3. User Accepts — User: "Yes." Organizer creates events "Client A: Homepage design" 9-12, 3-5.
 4. Email Client B — User: "Email Client B: following up on logo feedback, need by Wednesday EOD for timeline." Organizer drafts professional follow-up, sends.
 5. Deep Work Start — At 9am, scheduler: "Client work block starting. Opening Figma." Organizer opens Figma (approved app).
 6. Capture Revision — While designing: "Note: Client A wants darker header, more contrast." Organizer creates task "Client A: Darken header, increase contrast" under homepage task.
 7. Dentist Reminder — At 1:50pm, scheduler: "Dentist in 10 minutes. Wrap up in 5."
 8. Afternoon Block — At 3pm, scheduler: "Client work block resuming. Continue homepage?" User: "Yes."
 9. Invoice Prep — User: "Prepare invoice for Client C monthly retainer." Organizer creates task "Invoice Client C: May retainer $3,500" due Friday, adds line items from memory (retainer agreement terms).
10. Day Wrap — User: "Progress today?" Manager: "Client A homepage: hero section done, features section 50%. Darker header task added. Client B follow-up sent. Client C invoice task created. Dentist attended."
Validation Points: Multi-client project tracking, calendar-aware time blocking with conflict resolution, professional email drafting, routine-triggered app launch, in-flow task capture, scheduler reminders for external appointments, invoice preparation from memory.
## Scenario 2: "Content Creation Pipeline" — Routines + Reminders + Memory + System Tools
Preconditions: YouTuber/Content creator. Weekly pipeline: Research Mon, Script Tue, Film Wed, Edit Thu, Publish Fri. Routines for each. Equipment: Camera, mic, lights (smart plugs). Privacy mode for creative ideas.
Journey:
 1. Pipeline Overview — Sunday 7pm: "Set up next week's content pipeline." Organizer creates recurring routines: "Research: Monday 10-12," "Script: Tuesday 10-1," "Film: Wednesday 9-12," "Edit: Thursday 10-4," "Publish: Friday 9-11."
 2. Topic Capture — During week: "Idea: Video on 'Local-first AI assistants comparison'." Organizer stores in memory under "Content Ideas > YouTube > Tech comparisons" with tags.
 3. Research Routine — Monday 10am: Scheduler triggers. Organizer opens browser (approved), Notion research template. User researches, says: "Store: 'Poiesis vs. Cursor vs. Claude Code — key diff: local-first execution layer'." Organizer saves to memory.
 4. Script Routine — Tuesday 10am: "Starting script routine. Opening your script template." Organizer opens Notion script template, loads research from memory.
 5. Film Day Prep — Wednesday 8:30am: "Film routine in 30 mins. Check equipment." User: "Turn on camera, mic, lights." Organizer executes system tools (smart plugs via Level A control), confirms: "Camera on, mic on, key light 80%, fill light 60%."
 6. Barge-In During Filming — User filming, realizes forgot line: "Stop. What was the Poiesis differentiator line?" Organizer stops any TTS, retrieves from memory: "'Local-first execution layer — not just chat, but action.'"
 7. Edit Routine — Thursday 10am: "Edit routine starting. Opening DaVinci Resolve." Organizer opens DaVinci.
 8. Thumbnail Task — During edit: "Create task: Design thumbnail — split screen Poiesis logo vs cloud AI, text 'Local-first wins'." Organizer creates task under "Thursday Edit" project.
 9. Publish Routine — Friday 9am: "Publish routine. Upload to YouTube, schedule 10am, tweet thread." Organizer creates tasks for each step, opens YouTube Studio (approved app).
10. Post-Publish — User: "Log: Published 'Local-first AI assistants comparison' — 2.3k views in 1hr, 94% like ratio." Organizer stores in memory under "Content Performance > YouTube > 2024-Q2" for future reference.
Validation Points: Recurring routine creation for pipeline, idea capture to memory, routine-triggered app launches, smart home/equipment control via system tools, barge-in for line retrieval during filming, memory retrieval during creative work, performance logging to memory.
# User Type 5: Manager/Professional with Complex Workflows (Future Target)
## Scenario 1: "Cross-Functional Program Launch" — Planning + Calendar + Email + Deadlines + Proactive
Preconditions: Launching new product feature. 8-week timeline. Dependencies: Design → Eng → QA → Docs → Marketing. Team: 3 designers, 5 engineers, 2 QA, 1 tech writer, 2 marketers. Meetings: Weekly sync Mon 10am, Design review Wed 2pm, Eng standup daily 9:30am.
Journey:
 1. Launch Plan Creation — User: "Create launch plan for 'Smart Notifications' feature. 8 weeks. Milestones: Design freeze week 2, Code complete week 5, QA done week 7, Launch week 8." Organizer breaks into tasks with dependencies, creates milestones in calendar.
 2. Resource Allocation — User: "Assign design tasks to Maya and Jordan. Engineering to Alex, Sam, Riley." Organizer creates tasks with assignees (stored in task metadata), sets priorities.
 3. Calendar Sync — User: "Schedule design reviews for weeks 1 and 2." Organizer finds Wed 2pm slots, creates recurring "Design review: Smart Notifications" for weeks 1-2.
 4. Dependency Tracking — User: "Engineering can't start until design freeze." Organizer sets task dependency: "Eng: Backend API" blocked by "Design: API spec freeze."
 5. Email Stakeholders — User: "Email leadership: Launch plan approved, targeting July 15. Attach timeline." Organizer drafts, attaches generated timeline view, sends to VP Product, VP Eng, Marketing Dir.
 6. Weekly Sync Prep — Monday 9:45am: Scheduler: "Weekly sync in 15 mins. Status: Design 60%, Eng 0% (blocked), QA 0%, Docs 0%. Risks: Design freeze slip." Manager reads from task data + memory.
 7. Proactive Risk — Wednesday 1:30pm (before design review): Scheduler: "Design review in 30 mins. Design freeze milestone in 3 days. 2 tasks at risk: 'Mobile mockups' and 'Edge cases.' Maya OOO Thursday." Organizer surfaces risk.
 8. Mitigation — User: "Reassign mobile mockups to Jordan. Move edge cases to next sprint." Organizer updates tasks, notifies assignees via email draft.
 9. Launch Week — Week 8 Monday: "Launch week. Final checklist." Organizer reads: "QA sign-off ✓, Docs published ✓, Marketing assets ready ✓, Rollback plan documented ✓, On-call scheduled ✓."
10. Launch Day — Friday 9am: "Launch Smart Notifications." User: "Monitor for issues." Organizer creates task "Monitor launch metrics" with subtasks for each dashboard.
Validation Points: Complex multi-week project planning with dependencies, resource assignment, milestone calendar integration, stakeholder email with artifacts, proactive risk detection from scheduler, dependency-aware blocking, launch checklist verification.

## Scenario 2: "Meeting-Heavy Day with Context Switching" — Specialist Mode + Barge-In + System Tools + Memory
Preconditions: Back-to-back meetings 9am-4pm. 30-min gaps. Needs to capture actions, prep for next meeting, handle urgent Slack/email between meetings.
Journey:
 1. Meeting Prep — 8:45am: "Prep for 9am Q3 planning." Manager retrieves memory: "Q3 goals: Reduce churn to 3%, Launch 2 features, Hire 3 engineers. Last quarter: Churn 4.2%, launched 1, hired 2."
 2. During Meeting (Barge-In) — Manager speaking meeting agenda. User interrupts: "Create action: Sarah to model churn drivers by Friday." Manager stops, creates task, confirms.
 3. Gap 1 (9:30-10am) — User: "Email Sarah the churn modeling task." Organizer drafts/sends with context from meeting.
 4. Meeting 2 (10-11am): Design Review — User: "I want to talk to my Organizer." Enters specialist mode. "Note: New dashboard design approved. Handoff to eng by Wed." Organizer creates task "Handoff dashboard design to eng" due Wed, tags Alex/Sam.
 5. Exit Specialist — "Back to Manager." Manager resumes.
 6. Gap 2 (11-11:30am) — User: "Quick status on launch plan." Manager: "Design freeze on track. Eng blocked on API spec. QA resources confirmed."
 7. System Control — User: "Mute mic, camera off for next meeting." Organizer executes system tools (Level A: mute mic, camera off via approved app control).
 8. Meeting 3 (11:30-12:30): 1:1 — Scheduler pre-brief: "1:1 with Alex. Last time: burnout concerns, wants more backend ownership. Memory: prefers async updates."
 9. Urgent Email — During 1:1, phone buzzes (external). User: "Read urgent email." Organizer reads: "Security team: Vulnerability in auth library, patch by EOD."
10. Immediate Action — User: "Create critical task: Patch auth vulnerability. Assign to Riley. Block 2pm-4pm." Organizer creates P0 task, finds 2-4pm slot (meeting at 2pm — conflict!), proposes 4-6pm.
11. User Decides — "4-6pm. Move my 4pm sync." Organizer reschedules 4pm meeting, confirms with attendee via email draft.
12. End of Day — 4pm: "Summary." Manager: "6 meetings. 12 actions captured. Critical security patch scheduled 4-6pm. Design handoff Wed. Churn model Fri. 2 meetings rescheduled."

### Validation Points: Rapid context switching across meetings, barge-in during Manager speech, explicit specialist mode for focused note-taking, system tools for meeting controls (mic/camera), proactive pre-meeting briefs from memory, urgent interruption handling, conflict-aware rescheduling with stakeholder notification, end-of-day synthesis.
Cross-Cutting Validation Scenarios (All User Types)
Privacy Mode Enforcement
1. User in Privacy mode asks complex question requiring reasoning → verify local LLM used, no cloud request
2. User switches to Intelligence mode → same question → verify cloud LLM used, context firewall redacts PII
3. User asks "What's my API key?" → Policy blocks, responds "I can't share that"
Permission Tier Enforcement
1. Tier 1 (read_calendar) → executes silently
2. Tier 2 (create_task) → spoken confirmation "Creating task 'X'. Confirm?"
3. Tier 3 (send_email) → explicit confirmation "Send email to Y? Say yes to confirm."
4. Tier 4 (bulk_delete) → GUI confirmation dialog + password/voice phrase
Barge-In Stress Test
1. Long TTS response (30+ seconds) → user interrupts at 5s, 15s, 25s → verify immediate stop + new utterance capture
2. Rapid fire: User speaks → TTS starts → user interrupts → new TTS → user interrupts → verify no queue buildup
Memory Editing/Deletion
1. User: "Show my memories about Project X" → lists memories
2. User: "Edit memory 'Project X deadline' to July 15" → updates SQLite + ChromaDB
3. User: "Delete memory about old API key" → removes record + embedding, checks for duplicates
Offline/Degraded Mode
1. Network disconnected → voice still works for local tasks (system tools, local memory, local LLM)
2. STT fails → fallback to text input in HUD
3. TTS fails → text response in HUD
4. Cloud LLM timeout → fallback to local LLM with notice
These scenarios cover the complete request lifecycle (voice → VAD → STT → Policy → Manager → Organizer → Tools → Memory → LLM → TTS), permission tiers, privacy modes, specialist mode, scheduler proactive behavior, barge-in, memory operations, and system controls — exactly as specified in the PRD's MVP Definition of Done (Section 76).
---
name: cleanup-lab
description: Remove what a workshop lab created, with confirmation before deleting shared resources. Use when the learner finishes a lab or asks to clean up, reset, or delete lab resources.
---

# Clean up a lab

1. Open the lab's `AGENTS.md` and read its Cleanup section.
2. Tell the learner exactly what each cleanup command deletes. Point out anything that
   other learners could be using, such as a shared memory store or connection.
3. Run cleanup that affects only this learner's data (scoped by `LAB_ID`) after the
   learner confirms.
4. Run cleanup for shared resources only after the learner confirms that nobody else
   uses them.
5. Report the `RESULT:` line or exit code. Mention anything that cleanup doesn't
   remove, such as telemetry already recorded in Application Insights.

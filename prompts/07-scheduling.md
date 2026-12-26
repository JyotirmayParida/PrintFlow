Read AGENTS.md and docs/PROGRESS.md. Execute only this stage.

Implement server-side non-preemptive FCFS by approval time and SJF by selected pages times copies, with deterministic ties. Add a separate priority policy with aging and an operator-controlled Print next action. Ensure concurrent requests cannot claim the same job or run two workers on one virtual printer. Build a deterministic simulator with staggered arrivals, idle gaps and per-job waits. Verify the simultaneous 6-page then 3-page case at 3 seconds per page yields mean waits of 9 and 4.5 seconds. Test starvation mitigation and distinguish simulated time from actual rendering time.

Follow the verification and reporting instructions in AGENTS.md.

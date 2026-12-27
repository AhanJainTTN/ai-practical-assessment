# Ticket Lifecycle

Statuses in this application:

- **Open**: newly created and awaiting triage or assignment.
- **In Progress**: actively investigated or being worked.
- **Resolved**: a proposed solution has been provided.
- **Closed**: resolution confirmed or closure policy met (only from Resolved).
- **Cancelled**: work stopped without resolution (from Open or In Progress).

Typical happy path: **Open → In Progress → Resolved → Closed**.

Cancellation: **Open → Cancelled** or **In Progress → Cancelled** when the issue is withdrawn or no longer needed.

There is no Pending Customer or Reopened status. If the same unresolved issue continues, add a comment or keep the ticket In Progress. After Closed, use a **new ticket** for a materially different issue.

Do not mark a ticket Resolved merely to improve queue statistics.
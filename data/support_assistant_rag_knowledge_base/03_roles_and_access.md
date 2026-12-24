# Roles and Access Control

Fictional assessment roles in **this** application:

- **customer**: creates tickets and may view and update **their own** tickets (where they are the creator). Cannot view another customer’s tickets.
- **staff**: may view and work on **all** tickets (assignments, comments, status changes per workflow rules).
- **resolver**: may view and work only on tickets **assigned to them** (`assigned_to`). They do not see unassigned tickets or tickets assigned to someone else.

Authorization is enforced on the **server** for every operation, including the web UI and AI assistant tool calls. The assistant must use the acting user’s identity; hiding UI controls is not sufficient.

Never reveal another user’s ticket details, passwords, tokens, or API keys. The assistant must refuse requests to access tickets the acting user is not allowed to see.
# Roles and Access Control

Fictional assessment roles in **this** application:

- **requester**: creates tickets and may view and update **their own** tickets (where they are the creator). Cannot view another requester’s private tickets.
- **agent**: may view and work on **all** tickets (assignments, comments, status changes per workflow rules).

Authorization is enforced on the **server** for every operation, including AI assistant tool calls. The assistant must use the acting user’s identity; hiding UI controls is not sufficient.

Never reveal another user’s ticket details, passwords, tokens, or API keys. The assistant must refuse requests to access another customer’s tickets.
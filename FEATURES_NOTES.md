# LAN Messenger — Feature Notes

## What you can do

- **Secure sign-up:** Provide your name, username, email, a password with at least 8 characters including uppercase, lowercase, a number, and a special character, plus a security question and answer. Passwords and answers are stored as hashes.
- **Chat:** Find a user, open a direct chat, and send live messages.
- **Attachments:** Share files and images up to 10 MB. Images preview in chat; downloads require conversation access.
- **Message actions:** Edit your own messages, reply, forward to another chat, or react with 👍 ❤️ 😂 😮 😢 🙏.
- **Pinned messages:** Pin important messages in direct chats; only group admins can pin or unpin in groups. View pinned messages at the top or open the full list and jump to a message. Conversation members are notified when a message is pinned. Deleting a message also unpins it.
- **Delete and undo:** Delete a message for everyone. The sender can restore it within 10 minutes; after that, its original content and attachments are permanently removed.
- **Live chat:** See when someone is typing and whether your messages were delivered or read.
- **History:** Search messages in the current chat and scroll to load older messages.
- **Groups:** Create a named group, invite users, remove members as admin, or leave. If the admin leaves, another member becomes admin.
- **Notifications:** View unread message and group-invitation alerts in the sidebar. Opening a chat marks its notifications read. Browser alerts are optional.

## Quick test

1. Start the app: frontend at `http://localhost:5173`, backend at `http://localhost:8000`.
2. Register two accounts in separate browser sessions, then sign in.
3. Search for the other username and start a chat. Try messaging, replying, editing, reacting, pinning/unpinning, attaching a file, and deleting/undoing a message.
4. Create a group, add the second user, exchange a message, test admin-only pinning, member management, and leave.
5. Open the notification bell; optionally enable browser alerts.

## Notes

- Features requiring a second participant are easiest to test with two signed-in browser sessions.
- Attachment uploads are capped at 10 MB. Attachments are available only to conversation members.
- Security-question answers are saved for future account recovery; account-recovery and email OTP flows are not implemented yet.
- Backend tests: `cd backend; .\venv\Scripts\python.exe -m unittest test_groups_notifications test_message_lifecycle -v`
- Frontend checks: `cd frontend; npm run lint; npm run build`

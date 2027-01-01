# LAN Messenger — Feature Notes

## What you can do

- **Secure sign-up:** Provide your name, username, email, a password with at least 8 characters including uppercase, lowercase, a number, and a special character, plus a security question and answer. Passwords and answers are stored as hashes.
- **Chat:** Find a user, open a direct chat, and send live messages.
- **Attachments:** Share files and images up to 10 MB. Images preview in chat; downloads require conversation access.
- **Message actions:** Edit your own messages, reply, forward to another chat, or react with 👍 ❤️ 😂 😮 😢 🙏.
- **Pinned messages:** Pin important messages in direct chats; only group admins can pin or unpin in groups. View pinned messages at the top or open the full list and jump to a message. Conversation members are notified when a message is pinned. Deleting a message also unpins it.
- **Delete and undo:** Delete a message for everyone. The sender can restore it within 10 minutes; after that, its original content and attachments are permanently removed.
- **Live chat:** See when someone is typing and whether your messages were delivered or read.
- **History:** Search messages in the current chat, filter by start and end dates, and scroll to load older messages.
- **Chat appearance:** Choose a preset theme or custom background color, font, and message size for each chat. Preferences are saved in this browser on this device.
- **Scheduled messages:** Schedule a text message from the composer, review pending messages, or cancel them before delivery.
- **Timeline:** Add shared conversation events with optional reminders for active members.
- **Priority inbox:** Show chats with unread messages first, then sort by unread count and recent activity; switch to a recent-activity list at any time.
- **Groups:** Create a named group, invite users, remove members as admin, or leave. If the admin leaves, another member becomes admin.
- **Notifications:** View unread message and group-invitation alerts in the sidebar. Opening a chat marks its notifications read. Browser alerts are optional.

## Quick test

1. Start the app: frontend at `http://localhost:5173`, backend at `http://localhost:8000`.
2. Register two accounts in separate browser sessions, then sign in.
3. Search for the other username and start a chat. Try messaging, replying, editing, reacting, pinning/unpinning, attaching a file, and deleting/undoing a message.
4. Open chat appearance and change the theme, background, font, and message size. Refresh and verify the preferences persist for that chat in the same browser.
5. Search for a word with a start date and/or end date, then clear the search to restore chat history.
6. Schedule one message a minute ahead and cancel a second scheduled message. Keep the backend running and verify the first is delivered after its scheduled time.
7. Add a timeline event a few minutes ahead with an at-event reminder. Verify the reminder appears in notifications for the conversation members.
8. Send a message from the second account and verify its conversation rises in Priority Inbox; read it, then switch between Priority and Recent.
9. Create a group, add the second user, exchange a message, test admin-only pinning, member management, and leave.
10. Open the notification bell; optionally enable browser alerts.

## Notes

- Features requiring a second participant are easiest to test with two signed-in browser sessions.
- Scheduled delivery and timeline reminders are processed while the backend is running, on a roughly 10-second interval.
- Attachment uploads are capped at 10 MB. Attachments are available only to conversation members.
- Account recovery uses expiring, single-use email reset links and requires SMTP settings.
- Backend tests: `cd backend; python -m unittest discover`
- Frontend checks: `cd frontend; npm run lint; npm run build`

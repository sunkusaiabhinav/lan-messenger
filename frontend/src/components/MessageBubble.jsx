
import { useEffect, useState } from "react";
import {
  Clock3,
  Download,
  Forward,
  Pencil,
  Pin,
  PinOff,
  Reply,
  RotateCcw,
  Trash2,
} from "lucide-react";
import { fetchMessageAttachment } from "../api/conversations";

function MessageBubble({
  id,
  message,
  time,
  received,
  pendingAction,
  onDelete,
  onUndo,
  onEdit,
  onReply,
  onForward,
  onReact,
  onPin,
  onUnpin,
  canPin,
  isPinned,
  highlighted,
  conversations,
  token,
  onError,
}) {
  const [secondsRemaining, setSecondsRemaining] = useState(null);
  const [editing, setEditing] = useState(false);
  const [draft, setDraft] = useState(message.content);
  const [attachmentPreviews, setAttachmentPreviews] = useState({});
  const [previewErrors, setPreviewErrors] = useState({});
  const [forwardTargetId, setForwardTargetId] = useState("");
  const [expirySecondsRemaining, setExpirySecondsRemaining] = useState(null);
  const undoDeadline = message.undo_until
    ? new Date(message.undo_until).getTime()
    : null;
  const canUndo =
    !received &&
    message.is_deleted &&
    secondsRemaining !== null &&
    secondsRemaining > 0;
  const remainingLabel =
    secondsRemaining === null
      ? ""
      : `${Math.floor(secondsRemaining / 60)}:${String(
          secondsRemaining % 60
        ).padStart(2, "0")}`;
  const recipientReceipts = received
    ? []
    : (message.receipts || []).filter(
          (receipt) => receipt.user_id !== message.sender_id
        );
  const readCount = recipientReceipts.filter(
    (receipt) => receipt.status === "read"
  ).length;
  const deliveredCount = recipientReceipts.length;
  const expiryLabel =
    expirySecondsRemaining === null
      ? ""
      : expirySecondsRemaining >= 86400
        ? `${Math.ceil(expirySecondsRemaining / 86400)}d`
        : expirySecondsRemaining >= 3600
          ? `${Math.ceil(expirySecondsRemaining / 3600)}h`
          : expirySecondsRemaining >= 60
            ? `${Math.ceil(expirySecondsRemaining / 60)}m`
            : `${expirySecondsRemaining}s`;

  useEffect(() => {
    if (!undoDeadline || received) return undefined;

    const updateRemaining = () => {
      const remaining = Math.max(
        0,
        Math.ceil((undoDeadline - Date.now()) / 1000)
      );
      setSecondsRemaining(remaining);
      return remaining;
    };

    const initialTimerId = window.setTimeout(updateRemaining, 0);
    const timerId = window.setInterval(() => {
      if (updateRemaining() === 0) {
        window.clearInterval(timerId);
      }
    }, 1000);
    return () => {
      window.clearTimeout(initialTimerId);
      window.clearInterval(timerId);
    };
  }, [received, undoDeadline]);

  useEffect(() => {
    if (!message.expires_at) {
      return undefined;
    }

    const updateRemaining = () => {
      const remaining = Math.max(
        0,
        Math.ceil(
          (new Date(message.expires_at).getTime() - Date.now()) / 1000
        )
      );
      setExpirySecondsRemaining(remaining);
      return remaining;
    };

    const initialTimerId = window.setTimeout(updateRemaining, 0);
    const timerId = window.setInterval(() => {
      if (updateRemaining() === 0) {
        window.clearInterval(timerId);
      }
    }, 1000);
    return () => {
      window.clearTimeout(initialTimerId);
      window.clearInterval(timerId);
    };
  }, [message.expires_at]);

  useEffect(() => {
    let active = true;
    const objectUrls = [];
    const images = (message.attachments || []).filter((attachment) =>
      attachment.media_type.startsWith("image/")
    );

    images.forEach(async (attachment) => {
      try {
        const blob = await fetchMessageAttachment(
          token,
          attachment.download_url
        );
        const objectUrl = URL.createObjectURL(blob);
        objectUrls.push(objectUrl);
        if (active) {
          setAttachmentPreviews((current) => ({
            ...current,
            [attachment.id]: objectUrl,
          }));
        } else {
          URL.revokeObjectURL(objectUrl);
        }
      } catch {
        if (active) {
          setPreviewErrors((current) => ({
            ...current,
            [attachment.id]: true,
          }));
        }
      }
    });

    return () => {
      active = false;
      objectUrls.forEach((objectUrl) => URL.revokeObjectURL(objectUrl));
    };
  }, [message.attachments, token]);

  async function handleDownload(attachment) {
    try {
      const blob = await fetchMessageAttachment(
        token,
        attachment.download_url
      );
      const objectUrl = URL.createObjectURL(blob);
      const link = document.createElement("a");
      link.href = objectUrl;
      link.download = attachment.filename;
      link.click();
      window.setTimeout(() => URL.revokeObjectURL(objectUrl), 0);
    } catch (error) {
      onError(error.message);
    }
  }

  async function handleEdit(event) {
    event.preventDefault();
    const updated = await onEdit(message.id, draft.trim());
    if (updated) setEditing(false);
  }

  return (
    <div
      id={id}
      className={`message-row ${received ? "received" : "sent"}`}
    >
      <div
        className={`message-bubble${message.is_deleted ? " deleted" : ""}${
          highlighted ? " jump-highlight" : ""
        }`}
      >
        {message.reference && (
          <div className="message-reference">
            <strong>
              {message.reference.reference_type === "forward"
                ? "Forwarded"
                : `Reply to ${message.reference.sender_username}`}
            </strong>
            <span>
              {message.reference.is_deleted
                ? "This message was deleted"
                : message.reference.content}
            </span>
          </div>
        )}
        {editing ? (
          <form className="message-edit-form" onSubmit={handleEdit}>
            <input
              value={draft}
              onChange={(event) => setDraft(event.target.value)}
              maxLength={4000}
              aria-label="Edit message"
              autoFocus
            />
            <button type="submit" disabled={!draft.trim() || pendingAction}>
              Save
            </button>
            <button type="button" onClick={() => setEditing(false)}>
              Cancel
            </button>
          </form>
        ) : (
          <p>
            {message.is_deleted
              ? "This message was deleted"
              : message.content}
          </p>
        )}
        {!message.is_deleted && message.attachments?.length > 0 && (
          <div className="message-attachments">
            {message.attachments.map((attachment) =>
              attachment.media_type.startsWith("image/") ? (
                <div className="message-image-attachment" key={attachment.id}>
                  {attachmentPreviews[attachment.id] ? (
                    <img
                      src={attachmentPreviews[attachment.id]}
                      alt={attachment.filename}
                    />
                  ) : (
                    <span>
                      {previewErrors[attachment.id]
                        ? "Image preview unavailable"
                        : "Loading image..."}
                    </span>
                  )}
                  <button
                    type="button"
                    onClick={() => handleDownload(attachment)}
                    aria-label={`Download ${attachment.filename}`}
                    title={`Download ${attachment.filename}`}
                  >
                    <Download size={15} />
                  </button>
                </div>
              ) : (
                <button
                  type="button"
                  className="message-file-attachment"
                  key={attachment.id}
                  onClick={() => handleDownload(attachment)}
                >
                  <Download size={16} />
                  <span>{attachment.filename}</span>
                </button>
              )
            )}
          </div>
        )}
        {message.expires_at && (
          <span className="disappearing-label" title="Disappearing message">
            <Clock3 size={11} />
            {expiryLabel}
          </span>
        )}
        <span>{time}</span>
        {message.edited_at && !message.is_deleted && (
          <span className="message-edited-label">edited</span>
        )}
        {!received && deliveredCount > 0 && !message.is_deleted && (
          <span className="message-receipt">
            {readCount > 0
              ? `Read${readCount > 1 ? ` by ${readCount}` : ""}`
              : "Delivered"}
          </span>
        )}
        {!message.is_deleted && (
          <div className="message-reactions">
            {message.reactions?.map((reaction) => (
              <button
                type="button"
                key={reaction.emoji}
                className={reaction.reacted_by_me ? "reacted" : ""}
                onClick={() => onReact(message.id, reaction.emoji)}
                aria-label={`React ${reaction.emoji}, ${reaction.count} total`}
              >
                {reaction.emoji} {reaction.count}
              </button>
            ))}
            {["👍", "❤️", "😂"].map((emoji) => (
              <button
                type="button"
                key={emoji}
                className="reaction-quick"
                onClick={() => onReact(message.id, emoji)}
                aria-label={`React ${emoji}`}
              >
                {emoji}
              </button>
            ))}
          </div>
        )}
        {!message.is_deleted && (
          <div className="message-actions">
            {canPin && (
              <button
                type="button"
                onClick={() =>
                  isPinned
                    ? onUnpin(message.id)
                    : onPin(message.id)
                }
                disabled={pendingAction}
                title={isPinned ? "Unpin message" : "Pin message"}
              >
                {isPinned ? <PinOff size={14} /> : <Pin size={14} />}
                {isPinned ? "Unpin" : "Pin"}
              </button>
            )}
            <button type="button" onClick={() => onReply(message)}>
              <Reply size={14} />
              Reply
            </button>
            <label className="forward-message">
              <Forward size={14} />
              <span>Forward</span>
              <select
                value={forwardTargetId}
                onChange={(event) => {
                  const targetId = event.target.value;
                  setForwardTargetId("");
                  if (targetId) onForward(message.id, Number(targetId));
                }}
                aria-label="Forward message to conversation"
              >
                <option value="">Choose chat</option>
                {conversations
                  .filter((conversation) => conversation.id !== message.conversation_id)
                  .map((conversation) => (
                    <option key={conversation.id} value={conversation.id}>
                      {conversation.other_user?.username || conversation.name}
                    </option>
                  ))}
              </select>
            </label>
          </div>
        )}
        {!received && !message.is_deleted && (
          <div className="message-actions">
            <button
              type="button"
              onClick={() => {
                setDraft(message.content);
                setEditing(true);
              }}
              disabled={pendingAction}
              title="Edit message"
            >
              <Pencil size={14} />
              Edit
            </button>
            <button
              type="button"
              onClick={() => onDelete(message.id)}
              disabled={pendingAction}
              title="Delete for everyone"
            >
              <Trash2 size={14} />
              Delete
            </button>
          </div>
        )}
        {canUndo && (
          <div className="message-actions">
            <button
              type="button"
              onClick={() => onUndo(message.id)}
              disabled={pendingAction}
              title="Restore this message for everyone"
            >
              <RotateCcw size={14} />
              Undo ({remainingLabel})
            </button>
          </div>
        )}
      </div>
    </div>
  );
}

export default MessageBubble;

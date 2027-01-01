import { useEffect, useState } from "react";
import { CalendarDays, Trash2 } from "lucide-react";

function minimumDateTime() {
  const minimum = new Date(Date.now() + 60_000);
  const local = new Date(minimum.getTime() - minimum.getTimezoneOffset() * 60_000);
  return local.toISOString().slice(0, 16);
}

function TimelinePanel({
  token,
  conversationId,
  currentUserId,
  getEvents,
  createEvent,
  deleteEvent,
  onClose,
}) {
  const [events, setEvents] = useState([]);
  const [title, setTitle] = useState("");
  const [description, setDescription] = useState("");
  const [startsAt, setStartsAt] = useState("");
  const [reminderMinutes, setReminderMinutes] = useState("15");
  const [loading, setLoading] = useState(true);
  const [saving, setSaving] = useState(false);
  const [error, setError] = useState("");

  useEffect(() => {
    let active = true;
    getEvents(token, conversationId)
      .then(({ events: loadedEvents }) => {
        if (active) setEvents(loadedEvents);
      })
      .catch((requestError) => {
        if (active) setError(requestError.message);
      })
      .finally(() => {
        if (active) setLoading(false);
      });
    return () => {
      active = false;
    };
  }, [conversationId, getEvents, token]);

  async function handleSubmit(event) {
    event.preventDefault();
    setError("");
    setSaving(true);
    try {
      const created = await createEvent(token, conversationId, {
        title,
        description,
        starts_at: new Date(startsAt).toISOString(),
        reminder_minutes:
          reminderMinutes === "" ? null : Number(reminderMinutes),
      });
      setEvents((current) =>
        [...current, created].sort(
          (first, second) =>
            new Date(first.starts_at) - new Date(second.starts_at)
        )
      );
      setTitle("");
      setDescription("");
      setStartsAt("");
    } catch (requestError) {
      setError(requestError.message);
    } finally {
      setSaving(false);
    }
  }

  async function handleDelete(eventId) {
    setError("");
    try {
      await deleteEvent(token, conversationId, eventId);
      setEvents((current) => current.filter((event) => event.id !== eventId));
    } catch (requestError) {
      setError(requestError.message);
    }
  }

  return (
    <div className="feature-backdrop" onMouseDown={onClose}>
      <section
        className="feature-dialog timeline-dialog"
        role="dialog"
        aria-modal="true"
        aria-labelledby="timeline-title"
        onMouseDown={(event) => event.stopPropagation()}
      >
        <header className="feature-dialog-header">
          <div>
            <h2 id="timeline-title">Conversation timeline</h2>
            <p>Share an event and optionally remind everyone in this chat.</p>
          </div>
          <button type="button" onClick={onClose} aria-label="Close timeline">
            ×
          </button>
        </header>
        {error && <p className="feature-error" role="alert">{error}</p>}
        <form className="timeline-form" onSubmit={handleSubmit}>
          <label>
            Event title
            <input
              value={title}
              onChange={(event) => setTitle(event.target.value)}
              maxLength={120}
              required
            />
          </label>
          <label>
            Details
            <textarea
              value={description}
              onChange={(event) => setDescription(event.target.value)}
              maxLength={2000}
              rows={2}
            />
          </label>
          <div className="timeline-form-row">
            <label>
              Starts
              <input
                type="datetime-local"
                min={minimumDateTime()}
                value={startsAt}
                onChange={(event) => setStartsAt(event.target.value)}
                required
              />
            </label>
            <label>
              Reminder
              <select
                value={reminderMinutes}
                onChange={(event) => setReminderMinutes(event.target.value)}
              >
                <option value="">No reminder</option>
                <option value="0">At event time</option>
                <option value="5">5 minutes before</option>
                <option value="15">15 minutes before</option>
                <option value="60">1 hour before</option>
                <option value="1440">1 day before</option>
              </select>
            </label>
          </div>
          <button className="feature-primary-button" type="submit" disabled={saving}>
            {saving ? "Adding..." : "Add timeline event"}
          </button>
        </form>
        <div className="feature-list timeline-list">
          {loading && <p className="feature-empty">Loading events...</p>}
          {!loading && events.map((event) => (
            <article className="feature-list-item" key={event.id}>
              <div>
                <strong>{event.title}</strong>
                <span>
                  <CalendarDays size={13} />
                  {new Date(event.starts_at).toLocaleString()}
                </span>
                {event.description && <p>{event.description}</p>}
                <small>Added by {event.created_by_username}</small>
              </div>
              {event.created_by_id === currentUserId && (
                <button
                  type="button"
                  onClick={() => handleDelete(event.id)}
                  aria-label={`Delete ${event.title}`}
                  title="Delete event"
                >
                  <Trash2 size={16} />
                </button>
              )}
            </article>
          ))}
          {!loading && events.length === 0 && (
            <p className="feature-empty">No events yet. Add one above.</p>
          )}
        </div>
      </section>
    </div>
  );
}

export default TimelinePanel;

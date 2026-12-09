
function MessageBubble({ text, time, received }) {
  return (
    <div className={`message-row ${received ? "received" : "sent"}`}>
      <div className="message-bubble">
        <p>{text}</p>
        <span>{time}</span>
      </div>
    </div>
  );
}

export default MessageBubble;

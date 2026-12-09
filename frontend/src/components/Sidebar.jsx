
import {
  MessageCircle,
  Search,
  Settings,
  Plus,
} from "lucide-react";

const contacts = [
  { id: 1, name: "Abhinav", message: "Hey! How are you?", time: "10:30", online: true },
  { id: 2, name: "Rahul", message: "File received successfully", time: "09:45", online: true },
  { id: 3, name: "Priya", message: "See you tomorrow!", time: "Yesterday", online: false },
  { id: 4, name: "Kiran", message: "Let's discuss the project", time: "Yesterday", online: false },
];

function Sidebar({ selectedChat, onSelectChat }) {
  return (
    <aside className="sidebar">
      <div className="sidebar-header">
        <div className="brand">
          <MessageCircle size={27} />
          <h2>Messenger</h2>
        </div>
        <Settings size={20} />
      </div>

      <div className="search-box">
        <Search size={18} />
        <input placeholder="Search conversations..." />
        <Plus size={19} />
      </div>

      <h3 className="section-title">MESSAGES</h3>

      <div className="contact-list">
        {contacts.map((contact) => (
          <div
            key={contact.id}
            className={`contact ${
              selectedChat.id === contact.id ? "active" : ""
            }`}
            onClick={() => onSelectChat(contact)}
          >
            <div className="avatar">
              {contact.name[0]}
              {contact.online && <span className="online-dot" />}
            </div>

            <div className="contact-info">
              <strong>{contact.name}</strong>
              <p>{contact.message}</p>
            </div>

            <span className="contact-time">{contact.time}</span>
          </div>
        ))}
      </div>
    </aside>
  );
}

export default Sidebar;

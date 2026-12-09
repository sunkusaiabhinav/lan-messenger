
import { useState } from "react";
import Sidebar from "./components/Sidebar";
import ChatWindow from "./components/ChatWindow";
import "./App.css";

function App() {
  const [selectedChat, setSelectedChat] = useState({
    id: 1,
    name: "Abhinav",
    online: true,
  });

  return (
    <div className="messenger">
      <Sidebar
        selectedChat={selectedChat}
        onSelectChat={setSelectedChat}
      />

      <ChatWindow selectedChat={selectedChat} />
    </div>
  );
}

export default App;

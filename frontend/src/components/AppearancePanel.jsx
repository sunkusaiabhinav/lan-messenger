import { THEME_BACKGROUNDS, THEME_OPTIONS } from "./appearanceSettings";

function AppearancePanel({ appearance, onChange, onClose }) {
  function update(key, value) {
    onChange((current) => ({
      ...current,
      [key]: value,
      ...(key === "theme" ? { background: THEME_BACKGROUNDS[value] } : {}),
    }));
  }

  return (
    <div className="feature-backdrop" onMouseDown={onClose}>
      <section
        className="feature-dialog appearance-dialog"
        role="dialog"
        aria-modal="true"
        aria-labelledby="appearance-title"
        onMouseDown={(event) => event.stopPropagation()}
      >
        <header className="feature-dialog-header">
          <div>
            <h2 id="appearance-title">Customize this chat</h2>
            <p>Appearance is saved for this conversation on this device.</p>
          </div>
          <button type="button" onClick={onClose} aria-label="Close appearance">
            ×
          </button>
        </header>
        <div className="appearance-controls">
          <label>
            Chat theme
            <select
              value={appearance.theme}
              onChange={(event) => update("theme", event.target.value)}
            >
              {THEME_OPTIONS.map(([value, label]) => (
                <option key={value} value={value}>{label}</option>
              ))}
            </select>
          </label>
          <label>
            Message background
            <span className="appearance-color-control">
              <input
                type="color"
                value={appearance.background}
                onChange={(event) => update("background", event.target.value)}
                aria-label="Choose chat background color"
              />
              <span>{appearance.background}</span>
            </span>
          </label>
          <label>
            Font
            <select
              value={appearance.fontFamily}
              onChange={(event) => update("fontFamily", event.target.value)}
            >
              <option value="Inter, ui-sans-serif, system-ui, sans-serif">
                System
              </option>
              <option value="Georgia, serif">Serif</option>
              <option value="'Courier New', monospace">Monospace</option>
            </select>
          </label>
          <label>
            Message font size: {appearance.fontSize}px
            <input
              type="range"
              min="12"
              max="20"
              step="1"
              value={appearance.fontSize}
              onChange={(event) => update("fontSize", Number(event.target.value))}
            />
          </label>
        </div>
      </section>
    </div>
  );
}

export default AppearancePanel;

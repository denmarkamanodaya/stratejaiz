import { Icon } from "../components/ui/Icon";

/** Turnaround placeholder: game upload and review arrive with phase PA. */
export function ReviewScreen() {
  return (
    <section className="panel">
      <div className="ph"><h2>Turnaround</h2><span className="lbl">After a loss, before the next game</span></div>
      <div className="drop">
        <Icon name="upload" />
        <b>Drop the last game here</b>
        <span>Coming with phase PA: why the game slipped, what we learned about them, and a revised plan sent to Match Prep.</span>
        <button className="iconbtn" type="button" disabled>Load a new game</button>
      </div>
    </section>
  );
}

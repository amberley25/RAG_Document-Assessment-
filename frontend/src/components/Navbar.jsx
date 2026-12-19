import { NavLink } from "react-router-dom";
import "./Navbar.css";

function Navbar() {
  return (
    <header className="navbar">
      <div className="navbar__inner">
        <NavLink to="/" className="navbar__brand" end>
          <span className="navbar__brand-mark">R</span>
          <span>RAG Document Assessment</span>
        </NavLink>

        <nav className="navbar__links" aria-label="Main navigation">
          <NavLink to="/" end className={({ isActive }) => `navbar__link ${isActive ? "active" : ""}`}>
            Home
          </NavLink>
          <NavLink to="/documents" className={({ isActive }) => `navbar__link ${isActive ? "active" : ""}`}>
            Documents
          </NavLink>
          <NavLink to="/assessment" className={({ isActive }) => `navbar__link ${isActive ? "active" : ""}`}>
            Assessment
          </NavLink>
        </nav>
      </div>
    </header>
  );
}

export default Navbar;
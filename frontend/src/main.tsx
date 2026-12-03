import { StrictMode } from "react";
import { createRoot } from "react-dom/client";
import {
  BrowserRouter,
  Navigate,
  Route,
  Routes,
  useParams,
} from "react-router";
import { Acceso } from "./acceso";
import { PronosticoVista } from "./pronosticos";
import "leaflet/dist/leaflet.css";
import "./anual.css";

function DistritoAnterior() {
  const { id } = useParams();
  return (
    <Navigate replace to={id ? "/?distrito=" + encodeURIComponent(id) : "/"} />
  );
}

createRoot(document.getElementById("root")!).render(
  <StrictMode>
    <BrowserRouter>
      <a className="saltar" href="#contenido">
        Saltar al contenido
      </a>
      <div className="marca">
        <span>ODS 2</span> Alerta alimentaria
      </div>
      <main id="contenido">
        <Acceso>
          <Routes>
            <Route path="/" element={<PronosticoVista />} />
            <Route
              path="/modelo"
              element={<Navigate replace to="/?vista=evaluacion" />}
            />
            <Route path="/distritos/:id?" element={<DistritoAnterior />} />
            <Route path="*" element={<Navigate replace to="/" />} />
          </Routes>
        </Acceso>
      </main>
    </BrowserRouter>
  </StrictMode>,
);

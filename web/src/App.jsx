import { useEffect, useState } from 'react'
import { get } from './api.js'
import Inicio from './paginas/Inicio.jsx'
import Buscar from './paginas/Buscar.jsx'
import Fila from './paginas/Fila.jsx'
import Prospectos from './paginas/Prospectos.jsx'
import Proyectos from './paginas/Proyectos.jsx'
import Correos from './paginas/Correos.jsx'
import Plantillas from './paginas/Plantillas.jsx'
import Ajustes from './paginas/Ajustes.jsx'

const PAGINAS = [
  { ruta: 'inicio', texto: 'Inicio', icono: '◧', C: Inicio },
  { ruta: 'buscar', texto: 'Buscar negocios', icono: '⌕', C: Buscar },
  { ruta: 'fila', texto: 'Fila de WhatsApp', icono: '✆', C: Fila },
  { ruta: 'prospectos', texto: 'Prospectos', icono: '☰', C: Prospectos },
  { ruta: 'proyectos', texto: 'Proyectos', icono: '▣', C: Proyectos },
  { ruta: 'correos', texto: 'Correos', icono: '✉', C: Correos },
  { ruta: 'plantillas', texto: 'Mensajes', icono: '✎', C: Plantillas },
  { ruta: 'ajustes', texto: 'Ajustes', icono: '⚙', C: Ajustes },
]

function rutaActual() {
  const [ruta, consulta = ''] = window.location.hash.replace(/^#\/?/, '').split('?')
  return { ruta: ruta || 'inicio', params: Object.fromEntries(new URLSearchParams(consulta)) }
}

export function ir(ruta, params) {
  const q = params ? '?' + new URLSearchParams(params).toString() : ''
  window.location.hash = `/${ruta}${q}`
}

export default function App() {
  const [loc, setLoc] = useState(rutaActual)
  const [menu, setMenu] = useState(false)
  const [cuenta, setCuenta] = useState(null)

  useEffect(() => {
    const cambia = () => { setLoc(rutaActual()); setMenu(false); window.scrollTo(0, 0) }
    window.addEventListener('hashchange', cambia)
    return () => window.removeEventListener('hashchange', cambia)
  }, [])

  useEffect(() => {   // contador de la fila en el menú
    get('/api/resumen').then(r => setCuenta(r.listos_whatsapp)).catch(() => {})
  }, [loc])

  const pagina = PAGINAS.find(p => p.ruta === loc.ruta) || PAGINAS[0]
  const C = pagina.C
  return (
    <div className="marco">
      <header className="barra-movil">
        <button className="btn sec chico" onClick={() => setMenu(!menu)} aria-expanded={menu}>☰ Menú</button>
        <span className="marca-chica">Prospecta</span>
      </header>
      <nav className={`lateral ${menu ? 'abierto' : ''}`} aria-label="Secciones">
        <div className="marca">
          <img src="/icono.svg" alt="" width="34" height="34" />
          <div><strong>Prospecta</strong><small>Buscador de clientes</small></div>
        </div>
        {PAGINAS.map(p => (
          <a key={p.ruta} href={`#/${p.ruta}`} className={p.ruta === pagina.ruta ? 'activo' : ''}
             aria-current={p.ruta === pagina.ruta ? 'page' : undefined}>
            <span className="ico" aria-hidden="true">{p.icono}</span>{p.texto}
            {p.ruta === 'fila' && cuenta > 0 && <span className="globo">{cuenta}</span>}
          </a>
        ))}
        <p className="pie-lateral">Tus datos se guardan solo en esta computadora.</p>
      </nav>
      <main className="contenido">
        <C params={loc.params} key={pagina.ruta + JSON.stringify(loc.params)} />
      </main>
    </div>
  )
}

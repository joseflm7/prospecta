import { useEffect, useState } from 'react'
import { get, post } from './api.js'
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

function Actualizacion() {
  const [info, setInfo] = useState(null)
  const [estado, setEstado] = useState('')   // '', 'instalando', 'error'
  const [msj, setMsj] = useState('')

  useEffect(() => { get('/api/actualizacion').then(setInfo).catch(() => {}) }, [])

  async function actualiza() {
    setEstado('instalando'); setMsj('Descargando la versión nueva…')
    try {
      const r = await post('/api/actualizacion/instalar')
      if (!r.ok) { setEstado(''); setMsj(r.mensaje); return }
      setMsj(`Instalando la versión ${r.version}. Prospecta se cierra y se vuelve a abrir solo; esta página se recarga cuando esté lista.`)
      const inicio = Date.now()
      const espera = setInterval(async () => {
        try {
          const s = await get('/api/salud')
          if (s.version === r.version) { clearInterval(espera); window.location.reload() }
        } catch { /* todavía se está reiniciando */ }
        if (Date.now() - inicio > 120000) {
          clearInterval(espera); setEstado('error')
          setMsj(`Tardó más de lo normal. Cierra Prospecta y descarga la versión ${r.version} de github.com/joseflm7/prospecta/releases/latest; reemplaza tu Prospecta.exe con ella. Tus datos no se pierden.`)
        }
      }, 2000)
    } catch (e) { setEstado('error'); setMsj(e.message) }
  }

  if (!info?.hay && !msj) return null
  return (
    <div className="aviso-version" role="status">
      <span>{msj || <>Hay una versión nueva de Prospecta: <b>v{info.ultima}</b> (tienes la v{info.actual}).</>}</span>
      {info?.hay && estado !== 'instalando' && (info.puede_instalar
        ? <button className="btn chico" onClick={actualiza}>{estado === 'error' ? 'Reintentar' : 'Actualizar ahora'}</button>
        : <a className="btn chico" href={info.pagina} target="_blank" rel="noreferrer">Descargar</a>)}
      {estado === 'instalando' && <span className="girando" aria-hidden="true" />}
    </div>
  )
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
        <Actualizacion />
        <C params={loc.params} key={pagina.ruta + JSON.stringify(loc.params)} />
      </main>
    </div>
  )
}

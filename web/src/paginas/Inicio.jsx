import { useEffect, useState } from 'react'
import { Bar } from 'react-chartjs-2'
import { BarElement, CategoryScale, Chart, LinearScale, Tooltip } from 'chart.js'
import { fechaHora, get } from '../api.js'
import { Aviso, Cargando } from '../comunes.jsx'

Chart.register(BarElement, CategoryScale, LinearScale, Tooltip)

const FUENTE = { google: 'Google', osm: 'OpenStreetMap' }

function TablaTasa({ titulo, filas, max = 8, minimo = 2 }) {
  if (!filas || filas.length < minimo) return null   // una sola fila no compara nada
  const mejor = filas[0]
  return (
    <div>
      <h3>{titulo}</h3>
      <table>
        <thead><tr><th>{titulo}</th><th className="num">Contactados</th><th className="num">Contestaron</th><th className="num">Interesados</th></tr></thead>
        <tbody>
          {filas.slice(0, max).map(g => (
            <tr key={g.nombre} className={g === mejor && g.interesados > 0 ? 'destaca' : ''}>
              <td>{g.nombre}</td>
              <td className="num">{g.contactados}</td>
              <td className="num">{g.respondieron} ({g.tasa}%)</td>
              <td className="num">{g.interesados}</td>
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  )
}

function QueFunciona() {
  const [a, setA] = useState(null)
  useEffect(() => { get('/api/aprendizaje').then(setA).catch(() => {}) }, [])
  if (!a || a.contactados === 0) return null
  const porCiudad = a.ciudades.length > 1
  const porPlantilla = a.plantillas.length > 1
  return (
    <div className="tarjeta aprende">
      <h2>Qué te está funcionando</h2>
      <p className="nota">
        De {a.contactados} negocios contactados, {a.respondieron} contestaron ({a.tasa}%) y {a.interesados} se interesaron.
        {!a.confiable && ' Con menos de 15 contactos estos números todavía cambian mucho.'}
        {' '}La fila pone primero a los negocios que se parecen a los que sí te contestan.
      </p>
      {a.sugerencias.map(s => (
        <div key={s.grupo} className="sugerencia">
          <strong>Te contestan bien los de "{s.porque}".</strong> Prueba con giros parecidos que todavía no buscas:
          <div className="regiones">
            {s.giros.map(g => <span key={g} className="chip">{g}</span>)}
          </div>
          <a className="btn chico" href={`#/buscar?giros=${encodeURIComponent(s.giros.join(','))}`}>Buscarlos en varias ciudades</a>
        </div>
      ))}
      <div className="dos">
        <TablaTasa titulo="Giro" filas={a.giros} minimo={1} />
        <div>
          {porCiudad && <TablaTasa titulo="Ciudad" filas={a.ciudades} max={5} />}
          <TablaTasa titulo="Página web" filas={a.web} max={3} />
          {porPlantilla && <TablaTasa titulo="Mensaje" filas={a.plantillas} max={5} />}
        </div>
      </div>
    </div>
  )
}

export default function Inicio() {
  const [r, setR] = useState(null)
  const [aj, setAj] = useState(null)
  const [pr, setPr] = useState(null)
  useEffect(() => { get('/api/proyectos').then(d => setPr(d.resumen)).catch(() => {}) }, [])
  const [error, setError] = useState('')
  useEffect(() => {
    Promise.all([get('/api/resumen'), get('/api/ajustes')]).then(([a, b]) => { setR(a); setAj(b) }).catch(e => setError(e.message))
  }, [])
  if (error) return <Aviso tipo="error">{error}</Aviso>
  if (!r) return <Cargando />

  const pasos = []
  if (!aj.mi_nombre) pasos.push(<li key="n"><a href="#/ajustes">Escribe tu nombre</a> para que aparezca en tus mensajes.</li>)
  if (!r.total) pasos.push(<li key="b"><a href="#/buscar">Haz tu primera búsqueda</a> de negocios.</li>)
  const e = r.por_estado
  const embudo = [
    ['Encontrados', r.total], ['Contactados', r.contactados], ['Respondieron', r.respondieron],
    ['Interesados', e.interesado + e.cliente], ['Clientes', e.cliente],
  ]

  return (
    <section>
      <h1>Inicio</h1>
      {pasos.length > 0 && <div className="aviso"><strong>Para empezar:</strong><ul>{pasos}</ul></div>}
      <div className="kpis">
        <a className="kpi" href="#/fila">
          <span className="n">{r.listos_whatsapp}</span><span>listos para WhatsApp</span>
          <small>Hoy: {r.whatsapp_hoy} de {r.limite_whatsapp}</small>
        </a>
        <a className="kpi" href="#/fila?modo=seguimiento">
          <span className="n">{r.por_dar_seguimiento}</span><span>por dar seguimiento</span>
          <small>No han contestado; toca volver a escribirles</small>
        </a>
        {r.contestaron_sin_video > 0 && (
          <a className="kpi destacado" href="#/fila?modo=respuesta">
            <span className="n">{r.contestaron_sin_video}</span><span>te contestaron</span>
            <small>Mándales tu video y tu propuesta</small>
          </a>
        )}
        <a className="kpi" href="#/correos">
          <span className="n">{r.listos_correo}</span><span>con correo sin contactar</span>
          <small>Hoy: {r.correos_hoy} de {r.limite_correos}</small>
        </a>
        <div className="kpi">
          <span className="n">{r.tasa_respuesta === null ? '—' : `${r.tasa_respuesta}%`}</span><span>tasa de respuesta</span>
          <small>{r.respondieron} de {r.contactados} contactados</small>
        </div>
      </div>

      {pr && (pr.activos > 0 || pr.publicados > 0) && (
        <div className="kpis">
          <a className="kpi" href="#/proyectos"><span className="n">{pr.activos}</span><span>proyectos en proceso</span><small>{pr.publicados} publicados</small></a>
          <a className="kpi" href="#/proyectos"><span className="n">${Math.round(pr.por_cobrar).toLocaleString('es-MX')}</span><span>por cobrar</span></a>
          <a className="kpi" href="#/proyectos"><span className="n">{pr.visitas_30.toLocaleString('es-MX')}</span><span>visitas a tus páginas</span><small>últimos 30 días</small></a>
        </div>
      )}
      {pr && pr.alertas.length > 0 && (
        <div className="aviso"><strong>Proyectos que necesitan atención</strong>
          <ul>{pr.alertas.slice(0, 5).map((a, i) => <li key={i}><a href={`#/proyectos?id=${a.proyecto_id}`}>{a.cliente}</a>: {a.texto}</li>)}</ul>
        </div>
      )}
      <QueFunciona />
      <div className="dos">
        <div className="tarjeta">
          <h2>Tu embudo</h2>
          {r.total ? (
            <div style={{ height: 220 }}>
              <Bar data={{
                labels: embudo.map(x => x[0]),
                datasets: [{ data: embudo.map(x => x[1]), backgroundColor: '#1f6f6b', borderRadius: 4, borderSkipped: false, barThickness: 22 }],
              }} options={{
                indexAxis: 'y', maintainAspectRatio: false, plugins: { tooltip: { displayColors: false } },
                scales: { x: { beginAtZero: true, ticks: { precision: 0 }, grid: { color: '#eceae6' } }, y: { grid: { display: false } } },
              }} aria-label="Embudo de prospectos" />
            </div>
          ) : <p className="vacio">Aquí verás cuántos negocios encontraste, contactaste y cuántos se volvieron clientes.</p>}
        </div>
        <div className="tarjeta">
          <h2>Últimas búsquedas</h2>
          {r.busquedas.filter(b => b.giro !== 'prueba de clave').length === 0 && <p className="vacio">Todavía no buscas negocios.</p>}
          <ul className="lista-simple">
            {r.busquedas.filter(b => b.giro !== 'prueba de clave').slice(0, 6).map(b => (
              <li key={b.id}>
                <a href={`#/prospectos?busqueda=${b.id}`}><strong>{b.giro}</strong> en {b.ciudad}</a>
                <small className="bloque">{b.nuevos} nuevos de {b.encontrados} · {FUENTE[b.fuente]} · {fechaHora(b.creada)}</small>
              </li>
            ))}
          </ul>
          <a className="btn sec chico" href="#/buscar">Nueva búsqueda</a>
        </div>
      </div>
      {r.google_hoy > 0 && <p className="nota">Consultas a Google hoy: {r.google_hoy}{aj.google_tipo === 'demo' ? ' de 100 (clave demo)' : ''}.</p>}
    </section>
  )
}

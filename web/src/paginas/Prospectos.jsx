import { useEffect, useState } from 'react'
import { ARCHIVADOS, ESTADOS, abreWhatsapp, fechaHora, get, patch, post, telLindo } from '../api.js'
import { Aviso, Cargando, Estado, Faltantes, Probabilidad, Puntaje } from '../comunes.jsx'

const ACTIVIDAD = {
  whatsapp_enviado: 'WhatsApp enviado', correo_enviado: 'Correo enviado', correo_error: 'Error de correo',
  estado: 'Cambio', sitio_revisado: 'Se revisó su página', respuesta_enviada: 'Video y propuesta enviados',
}

function Detalle({ id, alCambiar, alCerrar }) {
  const [p, setP] = useState(null)
  const [notas, setNotas] = useState('')
  const [correo, setCorreo] = useState('')
  const [error, setError] = useState('')
  const [guardado, setGuardado] = useState('')

  async function carga() {
    const d = await get(`/api/prospectos/${id}`)
    setP(d); setNotas(d.notas); setCorreo(d.correo)
  }
  useEffect(() => { carga().catch(e => setError(e.message)) }, [id])  // eslint-disable-line react-hooks/exhaustive-deps
  useEffect(() => {
    const tecla = e => { if (e.key === 'Escape') alCerrar() }
    window.addEventListener('keydown', tecla)
    return () => window.removeEventListener('keydown', tecla)
  }, [alCerrar])

  async function guarda(datos, msj) {
    setError(''); setGuardado('')
    try {
      await patch(`/api/prospectos/${id}`, datos)
      await carga()
      setGuardado(msj)
      alCambiar()
    } catch (e) { setError(e.message) }
  }

  return (
    <aside className="panel-lateral" aria-label="Detalle del negocio">
      <button className="cerrar" onClick={alCerrar} aria-label="Cerrar">×</button>
      {!p ? <Cargando /> : (
        <>
          <h2>{p.nombre}</h2>
          <p className="meta">{p.giro} · {p.ciudad}</p>
          <p className="meta">{p.direccion}</p>
          <div className="fila-datos">
            <Puntaje n={p.puntaje} />
            <Estado e={p.estado} />
          </div>
          <p><Probabilidad nivel={p.nivel_prob} prob={p.prob} motivos={p.motivos_prob} /></p>
          {p.motivos_prob?.length > 0 && (
            <small className="tenue bloque">{p.motivos_prob.map(m => `${m.factor}: ${m.valor} (${m.sube ? 'te contestan más' : 'te contestan menos'})`).join(' · ')}</small>
          )}
          <Faltantes lista={p.faltantes} />
          <dl className="datos">
            <dt>Teléfono</dt><dd>{p.telefono ? telLindo(p.telefono) : (p.telefono_original || 'Sin teléfono')}</dd>
            <dt>Página</dt><dd>{p.sitio_web ? <a href={p.sitio_web} target="_blank" rel="noreferrer">{p.sitio_web}</a> : 'No encontrada'}</dd>
            {p.calificacion !== null && <><dt>Calificación</dt><dd>{p.calificacion} ({p.num_resenas} reseñas)</dd></>}
            {p.num_fotos !== null && <><dt>Fotos</dt><dd>{p.num_fotos >= 10 ? '10 o más' : p.num_fotos}</dd></>}
            <dt>Mapa</dt><dd>{p.maps_url ? <a href={p.maps_url} target="_blank" rel="noreferrer">Abrir</a> : '—'}</dd>
            <dt>Fuente</dt><dd>{p.fuente === 'google' ? 'Google' : 'OpenStreetMap'}</dd>
          </dl>
          {p.telefono && !['no_contactar', 'sin_whatsapp'].includes(p.estado) && (
            <>
              <button className="btn verde" onClick={() => abreWhatsapp(p.telefono, p.mensaje)}>
                {p.canal_mensaje === 'respuesta' ? 'Mandar video y propuesta' : 'Escribir por WhatsApp'}
              </button>
              {p.canal_mensaje === 'respuesta' && !p.tiene_video && <small className="tenue">Adjunta tu video en WhatsApp antes de enviar.</small>}
            </>
          )}
          {['respondio', 'interesado', 'cliente'].includes(p.estado) && (
            <button className="btn" onClick={async () => {
              try { const pr = await post('/api/proyectos', { prospecto_id: id }); window.location.hash = `/proyectos?id=${pr.id}` }
              catch (e) { setError(e.message) }
            }}>Crear proyecto</button>
          )}
          {ARCHIVADOS.includes(p.estado) && p.estado !== 'no_contactar' && (
            <button className="btn sec" onClick={async () => {
              try { await post(`/api/prospectos/${id}/accion`, { accion: 'reactivar' }); await carga(); setGuardado('Volvió a la fila de WhatsApp.'); alCambiar() }
              catch (e) { setError(e.message) }
            }}>Volver a ponerlo en la fila</button>
          )}
          <label>Estado
            <select value={p.estado} onChange={e => guarda({ estado: e.target.value }, 'Estado actualizado.')}>
              {Object.entries(ESTADOS).map(([k, v]) => <option key={k} value={k}>{v.texto}</option>)}
            </select>
          </label>
          <label>Correo
            <span className="en-fila">
              <input type="email" value={correo} onChange={e => setCorreo(e.target.value)} placeholder="correo@negocio.mx" />
              <button className="btn sec chico" disabled={correo === p.correo} onClick={() => guarda({ correo }, 'Correo guardado.')}>Guardar</button>
            </span>
          </label>
          <label>Notas
            <textarea rows={4} value={notas} onChange={e => setNotas(e.target.value)} placeholder="Qué te dijo, cuánto cotizaste, cuándo volver a llamar…" />
          </label>
          <button className="btn sec chico" disabled={notas === p.notas} onClick={() => guarda({ notas }, 'Notas guardadas.')}>Guardar notas</button>
          <Aviso tipo="ok">{guardado}</Aviso>
          <Aviso tipo="error">{error}</Aviso>
          <h3>Historial</h3>
          {p.actividad.length === 0 ? <p className="vacio">Sin actividad todavía.</p> : (
            <ul className="historial">
              {p.actividad.map((a, i) => <li key={i}><strong>{ACTIVIDAD[a.tipo] || a.tipo}</strong> {a.detalle && `· ${a.detalle}`}<small className="bloque">{fechaHora(a.creada)}</small></li>)}
            </ul>
          )}
        </>
      )}
    </aside>
  )
}

export default function Prospectos({ params }) {
  const [filtro, setFiltro] = useState({ estado: params.estado || '', q: '', con: '', orden: 'puntaje', busqueda: params.busqueda || '',
    vista: params.vista === 'archivados' ? 'archivados' : 'activos' })
  const [datos, setDatos] = useState(null)
  const [busquedas, setBusquedas] = useState([])
  const [abierto, setAbierto] = useState(null)
  const [pagina, setPagina] = useState(0)
  const [error, setError] = useState('')
  const POR_PAGINA = 50

  async function carga() {
    try {
      const q = new URLSearchParams({ ...filtro, limite: POR_PAGINA, desde: pagina * POR_PAGINA })
      setDatos(await get(`/api/prospectos?${q}`))
    } catch (e) { setError(e.message) }
  }
  useEffect(() => { const t = setTimeout(carga, 200); return () => clearTimeout(t) }, [filtro, pagina])  // eslint-disable-line react-hooks/exhaustive-deps
  useEffect(() => { get('/api/busquedas').then(setBusquedas).catch(() => {}) }, [])

  const cambia = (k, v) => { setPagina(0); setFiltro(f => ({ ...f, [k]: v })) }
  const total = datos?.total || 0

  return (
    <section>
      <div className="titulo-acciones">
        <h1>Prospectos</h1>
        <a className="btn sec chico" href="/api/exportar.xlsx" download>Descargar Excel</a>
      </div>
      <div className="pestanas" role="tablist">
        <button role="tab" aria-selected={filtro.vista === 'activos'} className={filtro.vista === 'activos' ? 'activa' : ''}
                onClick={() => { cambia('vista', 'activos'); cambia('estado', '') }}>Activos</button>
        <button role="tab" aria-selected={filtro.vista === 'archivados'} className={filtro.vista === 'archivados' ? 'activa' : ''}
                onClick={() => { cambia('vista', 'archivados'); cambia('estado', '') }}>
          Archivados{datos?.archivados ? ` (${datos.archivados})` : ''}</button>
      </div>
      {filtro.vista === 'archivados' && <p className="nota">Aquí quedan los que no les interesó, no contestaron después de todos sus mensajes, no tienen WhatsApp o pidieron no ser contactados. Ya no aparecen en la fila ni en tus búsquedas.</p>}
      <div className="filtros">
        <input type="search" placeholder="Buscar por nombre, giro, teléfono o nota" value={filtro.q} onChange={e => cambia('q', e.target.value)} aria-label="Buscar" />
        <select value={filtro.estado} onChange={e => cambia('estado', e.target.value)} aria-label="Estado">
          <option value="">Todos los estados</option>
          {Object.entries(ESTADOS).filter(([k]) => ARCHIVADOS.includes(k) === (filtro.vista === 'archivados'))
            .map(([k, v]) => <option key={k} value={k}>{v.texto}</option>)}
        </select>
        <select value={filtro.busqueda} onChange={e => cambia('busqueda', e.target.value)} aria-label="Búsqueda">
          <option value="">Todas las búsquedas</option>
          {busquedas.map(b => <option key={b.id} value={b.id}>{b.giro} · {b.ciudad}</option>)}
        </select>
        <select value={filtro.con} onChange={e => cambia('con', e.target.value)} aria-label="Con">
          <option value="">Con o sin datos</option>
          <option value="telefono">Con teléfono</option>
          <option value="correo">Con correo</option>
          <option value="sin_web">Sin página web</option>
        </select>
        <select value={filtro.orden} onChange={e => cambia('orden', e.target.value)} aria-label="Orden">
          <option value="puntaje">Más oportunidad primero</option>
          <option value="probable">Más probable que conteste</option>
          <option value="nombre">Por nombre</option>
          <option value="reciente">Cambiados recientemente</option>
          <option value="contacto">Contactados recientemente</option>
        </select>
      </div>
      <Aviso tipo="error">{error}</Aviso>
      {!datos ? <Cargando /> : total === 0 ? (
        <div className="tarjeta vacio-grande"><p>No hay negocios con esos filtros.</p><a className="btn" href="#/buscar">Buscar negocios</a></div>
      ) : (
        <>
          <p className="nota">{total} negocios</p>
          <div className="tabla-envoltura">
            <table className="tabla">
              <thead><tr><th>Negocio</th><th>Le falta</th><th>Teléfono</th><th>Estado</th><th>Prob. de respuesta</th><th className="num">Puntaje</th></tr></thead>
              <tbody>
                {datos.prospectos.map(p => (
                  <tr key={p.id} className={abierto === p.id ? 'sel' : ''} onClick={() => setAbierto(p.id)} tabIndex={0}
                      onKeyDown={e => { if (e.key === 'Enter') setAbierto(p.id) }}>
                    <td><strong>{p.nombre}</strong><small className="bloque">{p.giro}{p.ciudad ? ` · ${p.ciudad}` : ''}</small></td>
                    <td><Faltantes lista={p.faltantes} max={2} /></td>
                    <td className="sin-corte">{telLindo(p.telefono) || <span className="tenue">—</span>}{p.correo && <small className="bloque">{p.correo}</small>}</td>
                    <td><Estado e={p.estado} /></td>
                    <td><Probabilidad nivel={p.nivel_prob} prob={p.prob} corto /></td>
                    <td className="num"><Puntaje n={p.puntaje} /></td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
          {total > POR_PAGINA && (
            <div className="botones">
              <button className="btn sec chico" disabled={pagina === 0} onClick={() => setPagina(pagina - 1)}>Anterior</button>
              <span className="nota">Página {pagina + 1} de {Math.ceil(total / POR_PAGINA)}</span>
              <button className="btn sec chico" disabled={(pagina + 1) * POR_PAGINA >= total} onClick={() => setPagina(pagina + 1)}>Siguiente</button>
            </div>
          )}
        </>
      )}
      {abierto && <Detalle id={abierto} alCambiar={carga} alCerrar={() => setAbierto(null)} />}
    </section>
  )
}

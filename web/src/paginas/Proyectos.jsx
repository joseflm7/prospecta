import { useEffect, useState } from 'react'
import { Line } from 'react-chartjs-2'
import { CategoryScale, Chart, Filler, LinearScale, LineElement, PointElement, Tooltip } from 'chart.js'
import { abreWhatsapp, del, fechaHora, get, patch, post, telLindo } from '../api.js'
import { Aviso, Cargando } from '../comunes.jsx'

Chart.register(CategoryScale, LinearScale, LineElement, PointElement, Filler, Tooltip)

export const ETAPAS = {
  propuesta: { texto: 'Propuesta', clase: 'e-nuevo' },
  aceptado: { texto: 'Aceptado', clase: 'e-int' },
  en_desarrollo: { texto: 'En desarrollo', clase: 'e-cont' },
  revision: { texto: 'En revisión', clase: 'e-resp' },
  publicado: { texto: 'Publicado', clase: 'e-cli' },
  cancelado: { texto: 'Cancelado', clase: 'e-gris' },
}
const pesos = n => '$' + Math.round(n || 0).toLocaleString('es-MX')
const fechaCorta = iso => iso ? new Date(iso + 'T12:00').toLocaleDateString('es-MX', { day: 'numeric', month: 'short', year: 'numeric' }) : ''

function Etapa({ e }) {
  const d = ETAPAS[e] || { texto: e }
  return <span className={`estado ${d.clase || ''}`}>{d.texto}</span>
}

function Nuevo({ alCrear, alCancelar }) {
  const [f, setF] = useState({ cliente: '', telefono: '', precio: '', servicio: 'Página web + sistema de reseñas' })
  const [error, setError] = useState('')
  async function crea(e) {
    e.preventDefault()
    try {
      const p = await post('/api/proyectos', { ...f, precio: Number(f.precio) || 0 })
      alCrear(p)
    } catch (err) { setError(err.message) }
  }
  return (
    <form className="tarjeta form" onSubmit={crea}>
      <h2>Nuevo proyecto</h2>
      <p className="nota">Si el cliente salió de tus búsquedas, mejor créalo desde su ficha en Prospectos: así queda ligado.</p>
      <div className="fila">
        <label>Cliente<input required value={f.cliente} onChange={e => setF({ ...f, cliente: e.target.value })} placeholder="Nombre del negocio" /></label>
        <label>Teléfono<input value={f.telefono} onChange={e => setF({ ...f, telefono: e.target.value })} /></label>
      </div>
      <div className="fila">
        <label>Servicio<input value={f.servicio} onChange={e => setF({ ...f, servicio: e.target.value })} /></label>
        <label>Precio acordado<input type="number" min="0" value={f.precio} onChange={e => setF({ ...f, precio: e.target.value })} placeholder="4900" /></label>
      </div>
      <Aviso tipo="error">{error}</Aviso>
      <div className="botones"><button className="btn">Crear proyecto</button><button type="button" className="btn sec" onClick={alCancelar}>Cancelar</button></div>
    </form>
  )
}

function Lista({ alAbrir }) {
  const [d, setD] = useState(null)
  const [nuevo, setNuevo] = useState(false)
  const [error, setError] = useState('')
  useEffect(() => { get('/api/proyectos').then(setD).catch(e => setError(e.message)) }, [])
  if (!d) return error ? <Aviso tipo="error">{error}</Aviso> : <Cargando />
  const r = d.resumen
  return (
    <section>
      <div className="titulo-acciones">
        <h1>Proyectos</h1>
        {!nuevo && <button className="btn chico" onClick={() => setNuevo(true)}>Nuevo proyecto</button>}
      </div>
      <div className="kpis">
        <div className="kpi"><span className="n">{r.activos}</span><span>en proceso</span><small>{r.publicados} publicados</small></div>
        <div className="kpi"><span className="n">{pesos(r.por_cobrar)}</span><span>por cobrar</span><small>de proyectos aceptados</small></div>
        <div className="kpi"><span className="n">{pesos(r.cobrado_mes)}</span><span>cobrado este mes</span></div>
        <div className="kpi"><span className="n">{r.visitas_30.toLocaleString('es-MX')}</span><span>visitas a tus páginas</span><small>últimos 30 días</small></div>
      </div>
      {r.alertas.length > 0 && (
        <div className="aviso"><strong>Pendientes de atención</strong>
          <ul>{r.alertas.map((a, i) => <li key={i}><button className="enlace" onClick={() => alAbrir(a.proyecto_id)}>{a.cliente}</button>: {a.texto}</li>)}</ul>
        </div>
      )}
      {nuevo && <Nuevo alCrear={p => alAbrir(p.id)} alCancelar={() => setNuevo(false)} />}
      {d.proyectos.length === 0 && !nuevo && (
        <div className="tarjeta vacio-grande">
          <h2>Todavía no tienes proyectos</h2>
          <p>Cuando un prospecto se interese, ábrelo en Prospectos y da clic en "Crear proyecto". Aquí llevarás sus pagos, pendientes y las visitas de su página.</p>
        </div>
      )}
      <div className="proyectos">
        {d.proyectos.map(p => (
          <button key={p.id} className={`tarjeta proyecto ${p.alertas.length ? 'con-alerta' : ''}`} onClick={() => alAbrir(p.id)}>
            <div className="titulo-acciones"><h3>{p.cliente}</h3><Etapa e={p.etapa} /></div>
            <p className="meta">{p.servicio}</p>
            <div className="barra-progreso" title={`${p.pendientes_hechos} de ${p.pendientes_total} pendientes`}>
              <i style={{ width: `${p.pendientes_total ? p.pendientes_hechos * 100 / p.pendientes_total : 0}%` }} /></div>
            <div className="mini-datos">
              <span><b>{pesos(p.precio)}</b>precio</span>
              <span><b className={p.saldo > 0 && p.etapa !== 'propuesta' ? 'rojo' : ''}>{pesos(p.saldo)}</b>saldo</span>
              <span><b>{p.visitas_30.toLocaleString('es-MX')}</b>visitas 30 días</span>
            </div>
            {p.proxima_accion && <p className="proxima">Siguiente: {p.proxima_accion}{p.proxima_fecha ? ` · ${fechaCorta(p.proxima_fecha)}` : ''}</p>}
            {p.alertas.map((a, i) => <p key={i} className="alerta">{a}</p>)}
          </button>
        ))}
      </div>
    </section>
  )
}

function Visitas({ p, recarga, setError }) {
  const [sitios, setSitios] = useState(null)
  const [cargando, setCargando] = useState(false)
  const [copiado, setCopiado] = useState('')
  useEffect(() => {
    get('/api/cloudflare/sitios').then(r => setSitios(r.sitios)).catch(() => setSitios(false))
  }, [])

  async function actualiza() {
    setCargando(true); setError('')
    try { recarga(await post(`/api/proyectos/${p.id}/visitas`)) } catch (e) { setError(e.message) }
    setCargando(false)
  }
  async function reporte() {
    const r = await get(`/api/proyectos/${p.id}/reporte`)
    if (r.telefono && r.telefono.length === 10) abreWhatsapp(r.telefono, r.texto)
    else { await navigator.clipboard?.writeText(r.texto); setCopiado('Reporte copiado: pégalo en WhatsApp.') }
  }
  const sitio = sitios && sitios.find(s => s.sitio === p.cf_sitio)
  const codigo = sitio ? `<script defer src="https://static.cloudflareinsights.com/beacon.min.js" data-cf-beacon='{"token": "${sitio.token_sitio}"}'></script>` : ''
  const det = p.visitas_detalle
  const total = p.visitas_dias.reduce((a, d) => a + d.visitas, 0)

  return (
    <div className="tarjeta">
      <div className="titulo-acciones"><h2>Visitas de su página</h2>
        <span className="botones-chicos">
          <button className="btn sec chico" onClick={actualiza} disabled={cargando || !p.cf_sitio}>{cargando ? 'Actualizando…' : 'Actualizar'}</button>
          <button className="btn verde chico" onClick={reporte} disabled={!p.visitas_actualizado}>Mandar reporte</button>
        </span>
      </div>
      {sitios === false && <Aviso>Para ver visitas, conecta tu cuenta gratuita de Cloudflare en <a href="#/ajustes">Ajustes</a>.</Aviso>}
      {sitios && (
        <label>Página en Cloudflare
          <select value={p.cf_sitio} onChange={async e => { try { recarga(await patch(`/api/proyectos/${p.id}`, { cf_sitio: e.target.value })) } catch (err) { setError(err.message) } }}>
            <option value="">Elige la página de este cliente…</option>
            {sitios.map(s => <option key={s.sitio} value={s.sitio}>{s.host}</option>)}
          </select>
        </label>
      )}
      {sitios && sitios.length === 0 && <p className="nota">Primero agrega la página en Cloudflare → Web Analytics → "Add a site".</p>}
      {codigo && (
        <details className="codigo"><summary>Código para pegar en su página</summary>
          <p className="nota">Pégalo antes de <code>&lt;/body&gt;</code> en el index.html de la página del cliente.</p>
          <pre>{codigo}</pre>
          <button className="btn sec chico" onClick={() => { navigator.clipboard?.writeText(codigo); setCopiado('Código copiado.') }}>Copiar código</button>
        </details>
      )}
      <Aviso tipo="ok">{copiado}</Aviso>
      {p.visitas_actualizado ? (
        <>
          <p className="nota">{total.toLocaleString('es-MX')} visitas en 30 días · actualizado {fechaHora(p.visitas_actualizado)}</p>
          <div style={{ height: 200 }}>
            <Line data={{ labels: p.visitas_dias.map(d => fechaCorta(d.fecha).replace(/ \d{4}$/, '')),
              datasets: [{ data: p.visitas_dias.map(d => d.visitas), borderColor: '#1f6f6b', backgroundColor: 'rgba(31,111,107,.12)', fill: true, tension: .3, pointRadius: 0, borderWidth: 2 }] }}
              options={{ maintainAspectRatio: false, plugins: { tooltip: { displayColors: false, callbacks: { label: c => `${c.parsed.y} visitas` } } },
                scales: { x: { grid: { display: false }, ticks: { maxTicksLimit: 6 } }, y: { beginAtZero: true, ticks: { precision: 0 }, grid: { color: '#eceae6' } } } }}
              aria-label="Visitas por día de los últimos 30 días" />
          </div>
          {det && (
            <div className="tres-listas">
              {[['De dónde llegan', det.origenes], ['Dispositivo', det.dispositivos], ['Páginas más vistas', det.paginas]].map(([t, l]) => (
                <div key={t}><span className="etq">{t}</span>
                  <ul className="lista-barras">{(l || []).slice(0, 5).map(x => {
                    const max = Math.max(...l.map(y => y.vistas), 1)
                    return <li key={x.nombre}><span>{x.nombre}</span><b>{x.vistas}</b><i style={{ width: `${x.vistas * 100 / max}%` }} /></li>
                  })}{(!l || !l.length) && <li className="vacio">Sin datos</li>}</ul>
                </div>
              ))}
            </div>
          )}
        </>
      ) : p.cf_sitio && <p className="vacio">Da clic en "Actualizar" para traer las visitas.</p>}
    </div>
  )
}

function Detalle({ id, alVolver }) {
  const [p, setP] = useState(null)
  const [f, setF] = useState({})
  const [error, setError] = useState('')
  const [ok, setOk] = useState('')
  const [pago, setPago] = useState({ monto: '', concepto: '' })
  const [nuevoPend, setNuevoPend] = useState('')

  const recarga = d => { setP(d); setF(d) }
  useEffect(() => { get(`/api/proyectos/${id}`).then(recarga).catch(e => setError(e.message)) }, [id])

  async function guarda(campos, msj = 'Guardado.') {
    setError(''); setOk('')
    try { recarga(await patch(`/api/proyectos/${id}`, campos)); setOk(msj) } catch (e) { setError(e.message) }
  }
  async function accion(fn) {
    setError('')
    try { recarga(await fn()) } catch (e) { setError(e.message) }
  }
  if (!p) return error ? <Aviso tipo="error">{error}</Aviso> : <Cargando />
  const campo = (k, etiqueta, props = {}) => (
    <label>{etiqueta}<input value={f[k] ?? ''} onChange={e => setF({ ...f, [k]: e.target.value })} {...props} /></label>
  )
  const cambiado = ['cliente', 'contacto', 'telefono', 'servicio', 'precio', 'url_muestra', 'url_publica', 'dominio', 'dominio_vence', 'entrega', 'soporte_hasta', 'notas']
    .filter(k => String(f[k] ?? '') !== String(p[k] ?? ''))

  return (
    <section className="angosto-amplio">
      <button className="enlace" onClick={alVolver}>← Todos los proyectos</button>
      <div className="titulo-acciones" style={{ marginTop: '.6rem' }}>
        <div><h1>{p.cliente}</h1><p className="meta">{p.servicio}{p.telefono ? ` · ${telLindo(p.telefono)}` : ''}</p></div>
        <select className="selector-etapa" value={p.etapa} onChange={e => guarda({ etapa: e.target.value }, 'Etapa actualizada.')} aria-label="Etapa">
          {Object.entries(ETAPAS).map(([k, v]) => <option key={k} value={k}>{v.texto}</option>)}
        </select>
      </div>
      <div className="botones" style={{ marginTop: 0 }}>
        {p.telefono?.length === 10 && <button className="btn verde chico" onClick={() => abreWhatsapp(p.telefono, '')}>WhatsApp</button>}
        {p.url_muestra && <a className="btn sec chico" href={p.url_muestra} target="_blank" rel="noreferrer">Ver muestra</a>}
        {p.url_publica && <a className="btn sec chico" href={p.url_publica} target="_blank" rel="noreferrer">Ver página publicada</a>}
      </div>
      {p.alertas.map((a, i) => <Aviso key={i}>{a}</Aviso>)}
      <Aviso tipo="ok">{ok}</Aviso>
      <Aviso tipo="error">{error}</Aviso>

      <div className="kpis">
        <div className="kpi"><span className="n">{pesos(p.precio)}</span><span>precio</span></div>
        <div className="kpi"><span className="n">{pesos(p.pagado)}</span><span>pagado</span></div>
        <div className="kpi"><span className={`n ${p.saldo > 0 ? 'rojo' : ''}`}>{pesos(p.saldo)}</span><span>saldo</span></div>
        <div className="kpi"><span className="n">{p.pendientes_hechos}/{p.pendientes_total}</span><span>pendientes hechos</span></div>
      </div>

      <div className="tarjeta form">
        <h2>Siguiente paso</h2>
        <div className="fila">
          {campo('proxima_accion', '¿Qué toca hacer?', { placeholder: 'Ej. Escribirle para saber si decidió' })}
          <label>¿Cuándo?<input type="date" value={f.proxima_fecha || ''} onChange={e => setF({ ...f, proxima_fecha: e.target.value })} /></label>
        </div>
        <div><button className="btn chico" disabled={f.proxima_accion === p.proxima_accion && (f.proxima_fecha || '') === (p.proxima_fecha || '')}
          onClick={() => guarda({ proxima_accion: f.proxima_accion, proxima_fecha: f.proxima_fecha || '' })}>Guardar</button></div>
      </div>

      <div className="dos">
        <div className="tarjeta">
          <h2>Pendientes</h2>
          <ul className="checklist">
            {p.pendientes.map(x => (
              <li key={x.id} className={x.hecho ? 'hecho' : ''}>
                <label className="check"><input type="checkbox" checked={!!x.hecho} onChange={e => accion(() => patch(`/api/proyectos/${id}/pendientes/${x.id}`, { hecho: e.target.checked }))} /> {x.texto}</label>
                <button className="quitar" aria-label={`Quitar ${x.texto}`} onClick={() => accion(() => del(`/api/proyectos/${id}/pendientes/${x.id}`))}>×</button>
              </li>
            ))}
          </ul>
          <form className="en-fila" onSubmit={e => { e.preventDefault(); if (nuevoPend.trim()) accion(() => post(`/api/proyectos/${id}/pendientes`, { texto: nuevoPend })).then(() => setNuevoPend('')) }}>
            <input value={nuevoPend} onChange={e => setNuevoPend(e.target.value)} placeholder="Agregar pendiente" aria-label="Agregar pendiente" />
            <button className="btn sec chico">Agregar</button>
          </form>
        </div>
        <div className="tarjeta">
          <h2>Pagos</h2>
          {p.pagos.length === 0 ? <p className="vacio">Sin pagos todavía. Al registrar el anticipo, la propuesta pasa a "Aceptado".</p> : (
            <ul className="lista-simple">
              {p.pagos.map(x => <li key={x.id} className="en-fila"><span><b>{pesos(x.monto)}</b> {x.concepto && `· ${x.concepto}`}<small className="bloque">{fechaCorta(x.fecha)}</small></span>
                <button className="enlace" onClick={() => window.confirm('¿Borrar este pago?') && accion(() => del(`/api/proyectos/${id}/pagos/${x.id}`))}>Borrar</button></li>)}
            </ul>
          )}
          <form className="form" onSubmit={e => { e.preventDefault(); accion(() => post(`/api/proyectos/${id}/pagos`, { monto: Number(pago.monto), concepto: pago.concepto })).then(() => setPago({ monto: '', concepto: '' })) }}>
            <div className="fila">
              <label>Monto<input type="number" min="1" required value={pago.monto} onChange={e => setPago({ ...pago, monto: e.target.value })} placeholder={p.saldo ? String(Math.round(p.saldo)) : ''} /></label>
              <label>Concepto<input value={pago.concepto} onChange={e => setPago({ ...pago, concepto: e.target.value })} placeholder="Anticipo, liquidación…" /></label>
            </div>
            <div><button className="btn sec chico">Registrar pago</button></div>
          </form>
        </div>
      </div>

      <Visitas p={p} recarga={recarga} setError={setError} />

      <div className="tarjeta form">
        <h2>Datos del proyecto</h2>
        <div className="fila">{campo('cliente', 'Cliente')}{campo('contacto', 'Persona de contacto')}{campo('telefono', 'Teléfono')}</div>
        <div className="fila">{campo('servicio', 'Servicio')}{campo('precio', 'Precio', { type: 'number', min: 0 })}</div>
        <div className="fila">{campo('url_muestra', 'Enlace de la muestra')}{campo('url_publica', 'Enlace publicado')}</div>
        <div className="fila">{campo('dominio', 'Dominio', { placeholder: 'negocio.com.mx' })}{campo('dominio_vence', 'Dominio vence', { type: 'date' })}</div>
        <div className="fila">{campo('entrega', 'Fecha de entrega', { type: 'date' })}{campo('soporte_hasta', 'Soporte hasta', { type: 'date' })}</div>
        <label>Notas<textarea rows={4} value={f.notas || ''} onChange={e => setF({ ...f, notas: e.target.value })} /></label>
        <div className="botones">
          <button className="btn" disabled={!cambiado.length} onClick={() => guarda(Object.fromEntries(cambiado.map(k => [k, k === 'precio' ? Number(f[k]) || 0 : f[k]])))}>Guardar cambios</button>
          <button className="btn sec" onClick={async () => { if (window.confirm(`¿Borrar el proyecto de ${p.cliente}? Se pierden sus pagos y pendientes.`)) { await del(`/api/proyectos/${id}`); alVolver() } }}>Borrar proyecto</button>
        </div>
      </div>
    </section>
  )
}

export default function Proyectos({ params }) {
  const ir = id => { window.location.hash = id ? `/proyectos?id=${id}` : '/proyectos' }
  return params.id ? <Detalle id={params.id} alVolver={() => ir()} /> : <Lista alAbrir={ir} />
}

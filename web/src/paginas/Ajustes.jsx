import { useEffect, useState } from 'react'
import { MODOS_WHATSAPP, del, get, guardaModoWhatsapp, modoWhatsapp, post, put } from '../api.js'
import { Aviso, Cargando } from '../comunes.jsx'

function Secreto({ etiqueta, guardada, final, valor, alCambiar, ayuda }) {
  return (
    <label>{etiqueta}
      <input type="password" autoComplete="off" value={valor} onChange={e => alCambiar(e.target.value)}
             placeholder={guardada ? `Guardada (termina en …${final}). Escribe otra para cambiarla.` : 'Pégala aquí'} />
      {ayuda && <small>{ayuda}</small>}
    </label>
  )
}

export default function Ajustes() {
  const [aj, setAj] = useState(null)
  const [f, setF] = useState({})
  const [claves, setClaves] = useState({ google_clave: '', smtp_clave: '', cf_token: '' })
  const [modo, setModo] = useState(modoWhatsapp())
  const [bloq, setBloq] = useState([])
  const [nuevoBloq, setNuevoBloq] = useState('')
  const [msj, setMsj] = useState({})
  const [probando, setProbando] = useState('')

  async function carga() {
    const a = await get('/api/ajustes')
    setAj(a)
    setF(a)
    setBloq(await get('/api/no-contactar'))
  }
  useEffect(() => { carga().catch(e => setMsj({ error: e.message })) }, [])
  const cambia = (k, v) => setF(x => ({ ...x, [k]: v }))

  async function guarda(campos, seccion) {
    setMsj({})
    try {
      const datos = Object.fromEntries(campos.map(k => [k, f[k]]))
      for (const s of ['google_clave', 'smtp_clave', 'cf_token']) if (campos.includes(s) && claves[s]) datos[s] = claves[s].trim()
      for (const s of ['google_clave', 'smtp_clave', 'cf_token']) if (datos[s] === undefined || datos[s] === aj[s]) delete datos[s]
      for (const n of ['limite_whatsapp', 'limite_correos', 'dias_seguimiento', 'seguimientos', 'smtp_puerto']) if (n in datos) datos[n] = Number(datos[n])
      const a = await put('/api/ajustes', datos)
      setAj(a); setF(a); setClaves({ google_clave: '', smtp_clave: '', cf_token: '' })
      setMsj({ [seccion]: 'Guardado.' })
    } catch (e) { setMsj({ [`${seccion}_error`]: e.message }) }
  }

  async function prueba(ruta, seccion) {
    setProbando(seccion); setMsj({})
    try { setMsj({ [seccion]: (await post(ruta)).mensaje }) } catch (e) { setMsj({ [`${seccion}_error`]: e.message }) }
    setProbando('')
  }

  async function bloquea(e) {
    e.preventDefault()
    try { await post('/api/no-contactar', { valor: nuevoBloq }); setNuevoBloq(''); setBloq(await get('/api/no-contactar')) } catch (err) { setMsj({ bloq_error: err.message }) }
  }

  if (!aj) return msj.error ? <Aviso tipo="error">{msj.error}</Aviso> : <Cargando />
  return (
    <section className="angosto">
      <h1>Ajustes</h1>
      <p className="sub">Todo lo que escribes aquí, incluidas tus claves, se guarda solo en esta computadora.</p>

      <div className="tarjeta form">
        <h2>Tus datos</h2>
        <p className="nota">Aparecen en los mensajes. Presentarte con tu nombre real da confianza y es lo correcto.</p>
        <div className="fila">
          <label>Tu nombre<input value={f.mi_nombre} onChange={e => cambia('mi_nombre', e.target.value)} placeholder="José López" /></label>
          <label><span>Tu negocio <span className="opcional">(opcional)</span></span><input value={f.mi_negocio} onChange={e => cambia('mi_negocio', e.target.value)} /></label>
        </div>
        <div className="fila">
          <label><span>Tu teléfono <span className="opcional">(para correos)</span></span><input value={f.mi_telefono} onChange={e => cambia('mi_telefono', e.target.value)} /></label>
          <label>Tu página o portafolio<input value={f.mi_sitio} onChange={e => cambia('mi_sitio', e.target.value)} placeholder="https://…" /></label>
        </div>
        <label><span>Enlace de tu video <span className="opcional">(opcional)</span></span>
          <input value={f.mi_video} onChange={e => cambia('mi_video', e.target.value)} placeholder="https://youtu.be/…" />
          <small>Sube tu video a YouTube como "No listado" y pega aquí el enlace: saldrá en el mensaje para los que te contestan y en tus correos. Si lo dejas vacío, adjuntas el video a mano en WhatsApp.</small>
        </label>
        <label>Ciudad donde buscas normalmente<input value={f.ciudad} onChange={e => cambia('ciudad', e.target.value)} /></label>
        <Aviso tipo="ok">{msj.datos}</Aviso><Aviso tipo="error">{msj.datos_error}</Aviso>
        <div><button className="btn" onClick={() => guarda(['mi_nombre', 'mi_negocio', 'mi_telefono', 'mi_sitio', 'mi_video', 'ciudad'], 'datos')}>Guardar</button></div>
      </div>

      <div className="tarjeta form">
        <h2>Google Maps</h2>
        <fieldset>
          <legend>Tipo de clave</legend>
          <label className="opcion"><input type="radio" checked={f.google_tipo === 'demo'} onChange={() => cambia('google_tipo', 'demo')} />
            <span><strong>Clave demo</strong><small className="bloque">Gratis y sin tarjeta, 100 consultas al día. Sin fotos ni reseñas. Google la permite solo para pruebas.</small></span></label>
          <label className="opcion"><input type="radio" checked={f.google_tipo === 'completa'} onChange={() => cambia('google_tipo', 'completa')} />
            <span><strong>Clave con facturación</strong><small className="bloque">Agrega fotos, reseñas y calificación. Pon un tope de cuotas en Google Cloud para no pasar de lo gratis.</small></span></label>
        </fieldset>
        <Secreto etiqueta="Clave de API" guardada={aj.google_clave_guardada} final={aj.google_clave_final} valor={claves.google_clave}
                 alCambiar={v => setClaves(c => ({ ...c, google_clave: v }))}
                 ayuda={f.google_tipo === 'demo' ? 'Consíguela en developers.google.com/maps/demo-key con tu Gmail personal.' : 'Google Cloud → Credenciales. Restríngela a "Places API (New)".'} />
        <Aviso tipo="ok">{msj.google}</Aviso><Aviso tipo="error">{msj.google_error}</Aviso>
        <div className="botones">
          <button className="btn" onClick={() => guarda(['google_tipo', 'google_clave'], 'google')}>Guardar</button>
          <button className="btn sec" disabled={!aj.google_clave_guardada || probando === 'google'} onClick={() => prueba('/api/ajustes/probar-google', 'google')}>{probando === 'google' ? 'Probando…' : 'Probar clave'}</button>
        </div>
      </div>

      <div className="tarjeta form">
        <h2>Visitas de tus páginas (Cloudflare)</h2>
        <p className="nota">Cloudflare Web Analytics es gratis y no usa cookies. Crea tu cuenta en dash.cloudflare.com, agrega cada página en "Web Analytics" y crea un token de API con permisos de solo lectura: "Account Analytics: Read" y "Account Settings: Read".</p>
        <div className="fila">
          <label>ID de cuenta<input value={f.cf_cuenta} onChange={e => cambia('cf_cuenta', e.target.value)} placeholder="32 letras y números" />
            <small>Aparece en la página principal de tu cuenta, abajo a la derecha ("Account ID").</small></label>
          <Secreto etiqueta="Token de API" guardada={aj.cf_token_guardada} final={aj.cf_token_final} valor={claves.cf_token}
                   alCambiar={v => setClaves(c => ({ ...c, cf_token: v }))} />
        </div>
        <Aviso tipo="ok">{msj.cf}</Aviso><Aviso tipo="error">{msj.cf_error}</Aviso>
        <div className="botones">
          <button className="btn" onClick={() => guarda(['cf_cuenta', 'cf_token'], 'cf')}>Guardar</button>
          <button className="btn sec" disabled={!aj.cf_token_guardada || probando === 'cf'} onClick={() => prueba('/api/ajustes/probar-cloudflare', 'cf')}>{probando === 'cf' ? 'Probando…' : 'Probar conexión'}</button>
        </div>
      </div>

      <div className="tarjeta form">
        <h2>WhatsApp</h2>
        <label>Abrir los mensajes en
          <select value={modo} onChange={e => { setModo(e.target.value); guardaModoWhatsapp(e.target.value) }}>
            {Object.entries(MODOS_WHATSAPP).map(([k, v]) => <option key={k} value={k}>{v}</option>)}
          </select>
        </label>
        <div className="fila">
          <label>Límite de mensajes al día<input type="number" min={1} max={200} value={f.limite_whatsapp} onChange={e => cambia('limite_whatsapp', e.target.value)} />
            <small>Con un número nuevo, empieza con pocos (20–30) y sube poco a poco.</small></label>
          <label>Días antes de cada seguimiento<input type="number" min={1} max={60} value={f.dias_seguimiento} onChange={e => cambia('dias_seguimiento', e.target.value)} /></label>
          <label>Seguimientos a quien no contesta
            <select value={f.seguimientos} onChange={e => cambia('seguimientos', e.target.value)}>
              <option value="1">1 (2 mensajes en total)</option>
              <option value="2">2 (3 mensajes en total, recomendado)</option>
              <option value="3">3 (4 mensajes en total)</option>
            </select>
            <small>Muchas respuestas llegan en el segundo o tercer mensaje. El último usa la plantilla "Último mensaje".</small></label>
        </div>
        <Aviso tipo="ok">{msj.wa}</Aviso><Aviso tipo="error">{msj.wa_error}</Aviso>
        <div><button className="btn" onClick={() => guarda(['limite_whatsapp', 'dias_seguimiento', 'seguimientos'], 'wa')}>Guardar</button></div>
      </div>

      <div className="tarjeta form">
        <h2>Correo para enviar</h2>
        <p className="nota">Con Gmail: activa la verificación en dos pasos y crea una "contraseña de aplicación" en myaccount.google.com/apppasswords. No uses tu contraseña normal.</p>
        <div className="fila">
          <label>Tu correo<input type="email" value={f.smtp_usuario} onChange={e => cambia('smtp_usuario', e.target.value)} placeholder="tucorreo@gmail.com" /></label>
          <Secreto etiqueta="Contraseña de aplicación" guardada={aj.smtp_clave_guardada} final={aj.smtp_clave_final} valor={claves.smtp_clave}
                   alCambiar={v => setClaves(c => ({ ...c, smtp_clave: v }))} />
        </div>
        <div className="fila">
          <label>Servidor<input value={f.smtp_host} onChange={e => cambia('smtp_host', e.target.value)} /></label>
          <label>Puerto<input type="number" value={f.smtp_puerto} onChange={e => cambia('smtp_puerto', e.target.value)} /></label>
          <label>Límite al día<input type="number" min={1} max={300} value={f.limite_correos} onChange={e => cambia('limite_correos', e.target.value)} /></label>
        </div>
        <Aviso tipo="ok">{msj.correo}</Aviso><Aviso tipo="error">{msj.correo_error}</Aviso>
        <div className="botones">
          <button className="btn" onClick={() => guarda(['smtp_usuario', 'smtp_clave', 'smtp_host', 'smtp_puerto', 'limite_correos'], 'correo')}>Guardar</button>
          <button className="btn sec" disabled={!aj.smtp_clave_guardada || probando === 'correo'} onClick={() => prueba('/api/ajustes/probar-correo', 'correo')}>{probando === 'correo' ? 'Probando…' : 'Probar conexión'}</button>
        </div>
      </div>

      <div className="tarjeta form">
        <h2>No contactar</h2>
        <p className="nota">Teléfonos y correos de quienes pidieron no recibir mensajes. Aunque vuelvan a aparecer en una búsqueda, no entran a la fila.</p>
        <form className="en-fila" onSubmit={bloquea}>
          <input value={nuevoBloq} onChange={e => setNuevoBloq(e.target.value)} placeholder="Teléfono o correo" aria-label="Teléfono o correo" />
          <button className="btn sec chico">Agregar</button>
        </form>
        <Aviso tipo="error">{msj.bloq_error}</Aviso>
        {bloq.length === 0 ? <p className="vacio">Nadie en la lista.</p> : (
          <ul className="lista-simple">
            {bloq.map(b => (
              <li key={b.valor} className="en-fila"><span>{b.valor}<small className="bloque">{b.motivo}</small></span>
                <button className="enlace" onClick={async () => { await del(`/api/no-contactar/${encodeURIComponent(b.valor)}`); setBloq(await get('/api/no-contactar')) }}>Quitar</button></li>
            ))}
          </ul>
        )}
      </div>

      <div className="tarjeta">
        <h2>Tus datos en Excel</h2>
        <p>Descarga todos tus prospectos con su estado, notas y lo que le falta a cada uno.</p>
        <a className="btn sec" href="/api/exportar.xlsx" download>Descargar Excel</a>
      </div>
    </section>
  )
}

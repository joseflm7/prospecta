import { useEffect, useState } from 'react'
import { abreWhatsapp, get, patch, post, telLindo } from '../api.js'
import { Aviso, Cargando, Faltantes, Puntaje } from '../comunes.jsx'

export default function Fila({ params }) {
  const modo = ['seguimiento', 'respuesta'].includes(params.modo) ? params.modo : 'nuevos'
  const [datos, setDatos] = useState(null)
  const [texto, setTexto] = useState('')
  const [abierto, setAbierto] = useState(false)
  const [ignorarLimite, setIgnorarLimite] = useState(false)
  const [ocupado, setOcupado] = useState(false)
  const [error, setError] = useState('')
  const [hecho, setHecho] = useState('')

  async function carga() {
    setError('')
    try {
      const q = new URLSearchParams({ modo, ...(params.busqueda ? { busqueda: params.busqueda } : {}) })
      const d = await get(`/api/fila?${q}`)
      setDatos(d)
      setTexto(d.tarjetas[0]?.mensaje || '')
      setAbierto(false)
    } catch (e) {
      setError(e.message)
    }
  }
  useEffect(() => { carga() }, [modo])  // eslint-disable-line react-hooks/exhaustive-deps

  async function marca(accion, aviso) {
    const t = datos.tarjetas[0]
    setOcupado(true)
    try {
      await post(`/api/prospectos/${t.id}/accion`, { accion })
      setHecho(aviso.replace('{n}', t.nombre))
      await carga()
    } catch (e) {
      setError(e.message)
    } finally {
      setOcupado(false)
    }
  }

  async function marcaContesto(p) {
    try {
      await patch(`/api/prospectos/${p.id}`, { estado: 'respondio' })
      setHecho(`${p.nombre} quedó como "Respondió".`)
      setBuscados([]); setQuien('')
      await carga()
    } catch (e) { setError(e.message) }
  }

  const [quien, setQuien] = useState('')
  const [buscados, setBuscados] = useState([])
  useEffect(() => {
    if (modo !== 'respuesta' || quien.trim().length < 2) { setBuscados([]); return }
    const t = setTimeout(() => {
      get(`/api/prospectos?${new URLSearchParams({ q: quien, estado: 'contactado,sin_respuesta', limite: 6 })}`)
        .then(r => setBuscados(r.prospectos)).catch(() => {})
    }, 250)
    return () => clearTimeout(t)
  }, [quien, modo])

  function abre() {
    abreWhatsapp(datos.tarjetas[0].telefono, texto)
    setAbierto(true)
  }

  if (!datos) return error ? <Aviso tipo="error">{error}</Aviso> : <Cargando />
  const t = datos.tarjetas[0]
  const enLimite = modo !== 'respuesta' && datos.enviados_hoy >= datos.limite && !ignorarLimite
  const respuesta = modo === 'respuesta'

  return (
    <section className="angosto">
      <h1>Fila de WhatsApp</h1>
      <div className="pestanas" role="tablist">
        <a role="tab" aria-selected={modo === 'nuevos'} className={modo === 'nuevos' ? 'activa' : ''} href="#/fila">Primer mensaje</a>
        <a role="tab" aria-selected={modo === 'seguimiento'} className={modo === 'seguimiento' ? 'activa' : ''} href="#/fila?modo=seguimiento">Seguimiento</a>
        <a role="tab" aria-selected={respuesta} className={respuesta ? 'activa' : ''} href="#/fila?modo=respuesta">Contestaron</a>
      </div>
      {respuesta && (
        <div className="tarjeta form">
          <label>¿Quién te contestó? <small>Escribe su nombre o teléfono y márcalo; después te sale aquí el mensaje con tu video.</small>
            <input type="search" value={quien} onChange={e => setQuien(e.target.value)} placeholder="Nombre del negocio o teléfono" />
          </label>
          {buscados.length > 0 && (
            <ul className="lista-simple">
              {buscados.map(p => (
                <li key={p.id} className="en-fila">
                  <span><strong>{p.nombre}</strong><small className="bloque">{telLindo(p.telefono)} · {p.giro}</small></span>
                  <button className="btn sec chico" onClick={() => marcaContesto(p)}>Me contestó</button>
                </li>
              ))}
            </ul>
          )}
          {quien.trim().length >= 2 && buscados.length === 0 && <p className="vacio">No encontré negocios contactados con ese nombre o teléfono.</p>}
        </div>
      )}
      <div className={`contador ${respuesta ? 'oculto' : ''}`}>
        <span><strong>{datos.pendientes}</strong> en la fila</span>
        <span className={datos.enviados_hoy >= datos.limite ? 'rojo' : ''}>Enviados hoy: <strong>{datos.enviados_hoy}</strong> de {datos.limite}</span>
      </div>
      <Aviso>{datos.aviso && <>{datos.aviso} <a href="#/ajustes">Ir a Ajustes</a></>}</Aviso>
      <Aviso tipo="ok">{hecho}</Aviso>
      <Aviso tipo="error">{error}</Aviso>

      {!t && (
        <div className="tarjeta vacio-grande">
          {modo === 'nuevos'
            ? <><h2>No hay negocios en la fila</h2><p>Busca más negocios para seguir prospectando.</p><a className="btn" href="#/buscar">Buscar negocios</a></>
            : respuesta
              ? <><h2>No hay respuestas pendientes</h2><p>Cuando un negocio te conteste en WhatsApp, búscalo arriba y márcalo: aquí te sale el mensaje con tu video y tu propuesta.</p></>
              : <><h2>Nadie pendiente de seguimiento</h2><p>Aquí aparecen los negocios que no contestaron tu primer mensaje después de unos días.</p></>}
        </div>
      )}

      {t && enLimite && (
        <div className="tarjeta">
          <h2>Llegaste a tu límite de hoy</h2>
          <p>Mandar muchos mensajes a personas que no te conocen hace que WhatsApp marque tu número como spam y lo bloquee. Lo más seguro es seguir mañana.</p>
          <button className="btn sec" onClick={() => setIgnorarLimite(true)}>Seguir de todos modos</button>
        </div>
      )}

      {t && !enLimite && (
        <article className="tarjeta negocio">
          <header>
            <div>
              <h2>{t.nombre}</h2>
              <p className="meta">{t.giro}{t.direccion ? ` · ${t.direccion}` : ''}</p>
              <p className="meta">
                <strong>{telLindo(t.telefono)}</strong>
                {t.sitio_web && <> · <a href={t.sitio_web} target="_blank" rel="noreferrer">su página</a></>}
                {t.maps_url && <> · <a href={t.maps_url} target="_blank" rel="noreferrer">ver en el mapa</a></>}
                {t.intentos > 0 && <> · ya le escribiste {t.intentos} vez</>}
              </p>
            </div>
            <Puntaje n={t.puntaje} />
          </header>
          <Faltantes lista={t.faltantes} />
          {respuesta && (
            <Aviso>{datos.tiene_video
              ? 'El mensaje ya lleva el enlace de tu video.'
              : <>Al abrir WhatsApp, <strong>adjunta tu video</strong> con el clip (📎) antes de enviar. O guarda el enlace del video en <a href="#/ajustes">Ajustes</a> y saldrá dentro del mensaje.</>}</Aviso>
          )}
          <label className="mensaje">Mensaje <small>(puedes editarlo antes de abrir WhatsApp · plantilla: {t.plantilla || 'ninguna'})</small>
            <textarea rows={8} value={texto} onChange={e => setTexto(e.target.value)} />
          </label>
          {!abierto ? (
            <div className="botones">
              <button className="btn verde grande" onClick={abre} disabled={!texto.trim()}>Abrir en WhatsApp</button>
              {!respuesta && <button className="btn sec" onClick={() => marca('saltar', 'Saltaste {n}: vuelve a la fila mañana.')} disabled={ocupado}>Saltar por hoy</button>}
              {modo === 'seguimiento' && <button className="btn sec" onClick={() => marca('no_contesto', '{n} pasó a Archivados (no contestó).')} disabled={ocupado}>No insistir, archivar</button>}
            </div>
          ) : (
            <div className="confirma">
              <p><strong>¿Cómo te fue?</strong> {respuesta ? 'Márcalo cuando hayas enviado el mensaje y el video.' : 'Si WhatsApp dijo que el número no está en WhatsApp, márcalo para no volver a intentarlo.'}</p>
              <div className="botones">
                {respuesta
                  ? <button className="btn verde" onClick={() => marca('respuesta_enviada', 'Listo: le mandaste el video a {n}.')} disabled={ocupado}>Lo envié ✓</button>
                  : <>
                    <button className="btn verde" onClick={() => marca('whatsapp_enviado', 'Listo: {n} quedó como contactado.')} disabled={ocupado}>Lo envié ✓</button>
                    <button className="btn sec" onClick={() => marca('sin_whatsapp', '{n} no tiene WhatsApp.')} disabled={ocupado}>No tiene WhatsApp</button>
                  </>}
                <button className="btn sec" onClick={abre}>Abrir otra vez</button>
                {!respuesta && <button className="btn sec" onClick={() => marca('saltar', 'Saltaste {n}.')} disabled={ocupado}>Saltar</button>}
              </div>
            </div>
          )}
          <p className="nota">
            Si el negocio te pide que no le escribas: <button className="enlace" disabled={ocupado}
              onClick={() => marca('no_contactar', '{n} quedó en tu lista de "no contactar".')}>marcar como "no contactar"</button>.
          </p>
        </article>
      )}
      <p className="nota">Prospecta no manda mensajes por ti: tú das clic en enviar dentro de WhatsApp. Así tu número no corre riesgo de bloqueo por envío automático. Cambia cómo se abre WhatsApp en <a href="#/ajustes">Ajustes</a>.</p>
    </section>
  )
}

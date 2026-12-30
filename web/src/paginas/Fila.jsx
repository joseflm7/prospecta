import { useEffect, useState } from 'react'
import { abreWhatsapp, get, post, telLindo } from '../api.js'
import { Aviso, Cargando, Faltantes, Puntaje } from '../comunes.jsx'

export default function Fila({ params }) {
  const modo = params.modo === 'seguimiento' ? 'seguimiento' : 'nuevos'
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

  function abre() {
    abreWhatsapp(datos.tarjetas[0].telefono, texto)
    setAbierto(true)
  }

  if (!datos) return error ? <Aviso tipo="error">{error}</Aviso> : <Cargando />
  const t = datos.tarjetas[0]
  const enLimite = datos.enviados_hoy >= datos.limite && !ignorarLimite

  return (
    <section className="angosto">
      <h1>Fila de WhatsApp</h1>
      <div className="pestanas" role="tablist">
        <a role="tab" aria-selected={modo === 'nuevos'} className={modo === 'nuevos' ? 'activa' : ''} href="#/fila">Primer mensaje</a>
        <a role="tab" aria-selected={modo === 'seguimiento'} className={modo === 'seguimiento' ? 'activa' : ''} href="#/fila?modo=seguimiento">Seguimiento</a>
      </div>
      <div className="contador">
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
          <label className="mensaje">Mensaje <small>(puedes editarlo antes de abrir WhatsApp · plantilla: {t.plantilla || 'ninguna'})</small>
            <textarea rows={8} value={texto} onChange={e => setTexto(e.target.value)} />
          </label>
          {!abierto ? (
            <div className="botones">
              <button className="btn verde grande" onClick={abre} disabled={!texto.trim()}>Abrir en WhatsApp</button>
              <button className="btn sec" onClick={() => marca('saltar', 'Saltaste {n}: vuelve a la fila mañana.')} disabled={ocupado}>Saltar por hoy</button>
            </div>
          ) : (
            <div className="confirma">
              <p><strong>¿Cómo te fue?</strong> Si WhatsApp dijo que el número no está en WhatsApp, márcalo para no volver a intentarlo.</p>
              <div className="botones">
                <button className="btn verde" onClick={() => marca('whatsapp_enviado', 'Listo: {n} quedó como contactado.')} disabled={ocupado}>Lo envié ✓</button>
                <button className="btn sec" onClick={() => marca('sin_whatsapp', '{n} no tiene WhatsApp.')} disabled={ocupado}>No tiene WhatsApp</button>
                <button className="btn sec" onClick={abre}>Abrir otra vez</button>
                <button className="btn sec" onClick={() => marca('saltar', 'Saltaste {n}.')} disabled={ocupado}>Saltar</button>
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

import { useEffect, useRef, useState } from 'react'
import { get, post } from '../api.js'
import { Aviso, Cargando } from '../comunes.jsx'

const TIPO = { busqueda: 'Búsqueda en varias ciudades', correos: 'Enviando correos', sitios: 'Buscando correos en páginas web' }

export default function Correos() {
  const [d, setD] = useState(null)
  const [cuantos, setCuantos] = useState(10)
  const [error, setError] = useState('')
  const reloj = useRef(null)

  async function carga() {
    try {
      const r = await get('/api/correos/estado')
      setD(r)
      clearTimeout(reloj.current)
      if (r.trabajo.activo) reloj.current = setTimeout(carga, 1500)
    } catch (e) { setError(e.message) }
  }
  useEffect(() => { carga(); return () => clearTimeout(reloj.current) }, [])

  async function accion(ruta, datos) {
    setError('')
    try { await post(ruta, datos); await carga() } catch (e) { setError(e.message) }
  }

  if (!d) return error ? <Aviso tipo="error">{error}</Aviso> : <Cargando />
  const t = d.trabajo
  const restantes = Math.max(0, d.limite - d.enviados_hoy)

  return (
    <section className="angosto">
      <h1>Correos</h1>
      <p className="sub">La mayoría de los negocios chicos se contacta por WhatsApp, pero cuando un negocio publica su correo, Prospecta puede escribirle por ahí en automático, en tandas pequeñas y con pausas.</p>
      <Aviso tipo="error">{error}</Aviso>

      {t.tipo && (
        <div className={`tarjeta trabajo ${t.activo ? 'activo' : ''}`} role="status">
          <h2>{TIPO[t.tipo]}{t.activo ? '…' : ''}</h2>
          <progress max={t.total || 1} value={t.hechos + (t.tipo === 'correos' ? t.errores : 0)} />
          <p>{t.mensaje}</p>
          <p className="nota">{t.hechos} de {t.total}{t.errores ? ` · ${t.errores} ${t.tipo === 'sitios' ? 'sin correo' : 'con error'}` : ''}</p>
          {t.activo && <button className="btn sec chico" onClick={() => accion('/api/trabajo/parar')}>Detener</button>}
        </div>
      )}

      <div className="tarjeta">
        <h2>1. Conseguir correos</h2>
        <p>Revisa la página web de los negocios que tienen una y toma el correo de contacto que publican.</p>
        <p className="nota">Negocios con página por revisar: <strong>{d.sitios_por_revisar}</strong></p>
        <button className="btn sec" disabled={t.activo || !d.sitios_por_revisar} onClick={() => accion('/api/correos/buscar-en-sitios')}>Buscar correos en sus páginas</button>
      </div>

      <div className="tarjeta">
        <h2>2. Enviar</h2>
        {d.falta ? <Aviso>{d.falta} <a href="#/ajustes">Ir a Ajustes</a></Aviso> : (
          <>
            <p>Negocios nuevos con correo: <strong>{d.listos}</strong> · Enviados hoy: <strong>{d.enviados_hoy}</strong> de {d.limite}</p>
            <div className="en-fila">
              <label className="en-linea">¿Cuántos?
                <input type="number" min={1} max={Math.max(1, restantes)} value={cuantos} onChange={e => setCuantos(Number(e.target.value))} />
              </label>
              <button className="btn" disabled={t.activo || !d.listos || !restantes} onClick={() => accion('/api/correos/enviar', { cuantos })}>Enviar tanda</button>
            </div>
            <p className="nota">Entre cada correo hay una pausa de medio minuto aproximadamente: así tu cuenta no parece de spam. Puedes seguir usando Prospecta mientras tanto, pero no la cierres.</p>
          </>
        )}
        <p className="nota">Cada correo dice quién eres y cómo pedir no recibir más (respondiendo "BAJA"). Si alguien lo pide, márcalo como "No contactar" y no se le vuelve a escribir. Revisa el texto en <a href="#/plantillas">Mensajes</a>.</p>
      </div>
    </section>
  )
}

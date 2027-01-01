import { useEffect, useRef, useState } from 'react'
import { get, post } from '../api.js'
import { Aviso } from '../comunes.jsx'

const renglones = t => [...new Set(t.split('\n').map(x => x.trim()).filter(x => x.length >= 2))]

export default function Buscar({ params = {} }) {
  const [giros, setGiros] = useState([])
  const [regiones, setRegiones] = useState({})
  const [aj, setAj] = useState(null)
  const [googleHoy, setGoogleHoy] = useState(0)
  const [varias, setVarias] = useState(Boolean(params.giros))
  const [f, setF] = useState({ giro: '', ciudad: '', fuente: 'osm', paginas: 3 })
  const [listaGiros, setListaGiros] = useState((params.giros || '').split(',').filter(Boolean).join('\n'))
  const [listaCiudades, setListaCiudades] = useState('')
  const [enviando, setEnviando] = useState(false)
  const [res, setRes] = useState(null)
  const [trabajo, setTrabajo] = useState(null)
  const [error, setError] = useState('')
  const sondeo = useRef(null)

  useEffect(() => {
    Promise.all([get('/api/giros'), get('/api/ajustes'), get('/api/resumen'), get('/api/trabajo')]).then(([g, a, r, t]) => {
      setGiros(g.giros)
      setRegiones(g.regiones || {})
      setAj(a)
      setGoogleHoy(r.google_hoy || 0)
      setF(x => ({ ...x, ciudad: a.ciudad || '', fuente: a.google_clave_guardada ? 'google' : 'osm' }))
      setListaCiudades(c => c || a.ciudad || '')
      if (t.activo && t.tipo === 'busqueda') { setVarias(true); setTrabajo(t); sigue() }
    }).catch(e => setError(e.message))
    return () => clearInterval(sondeo.current)
  }, [])  // eslint-disable-line react-hooks/exhaustive-deps

  const cambia = (k, v) => setF(x => ({ ...x, [k]: v }))

  function sigue() {
    clearInterval(sondeo.current)
    sondeo.current = setInterval(async () => {
      try {
        const t = await get('/api/trabajo')
        setTrabajo(t)
        if (!t.activo) clearInterval(sondeo.current)
      } catch { /* se reintenta */ }
    }, 1000)
  }

  async function busca(e) {
    e.preventDefault()
    setEnviando(true); setError(''); setRes(null); setTrabajo(null)
    try {
      if (varias) {
        const t = await post('/api/buscar-varios', { giros: renglones(listaGiros), ciudades: renglones(listaCiudades),
          fuente: f.fuente, paginas: Number(f.paginas) })
        setTrabajo(t); sigue()
      } else {
        setRes(await post('/api/buscar', { ...f, paginas: Number(f.paginas) }))
      }
    } catch (err) {
      setError(err.message)
    } finally {
      setEnviando(false)
    }
  }

  function agregaCiudades(lista) {
    setListaCiudades(actual => [...new Set([...renglones(actual), ...lista])].join('\n'))
  }

  const sinClave = aj && !aj.google_clave_guardada
  const nG = renglones(listaGiros).length
  const nC = renglones(listaCiudades).length
  const combos = nG * nC
  const demo = aj?.google_tipo === 'demo'
  const consultas = f.fuente === 'google' ? combos * (demo && combos > 1 ? 1 : Number(f.paginas)) : 0
  const corriendo = trabajo?.activo
  const r = trabajo?.resultado

  return (
    <section className="angosto">
      <h1>Buscar negocios</h1>
      <p className="sub">Prospecta trae los negocios, revisa qué les falta y los ordena. Como vendes en línea, no te limites a tu ciudad: busca en varias de una vez.</p>
      <div className="pestanas" role="tablist">
        <button type="button" role="tab" aria-selected={!varias} className={!varias ? 'activa' : ''} onClick={() => setVarias(false)}>Una búsqueda</button>
        <button type="button" role="tab" aria-selected={varias} className={varias ? 'activa' : ''} onClick={() => setVarias(true)}>Varias ciudades o giros</button>
      </div>
      <form className="tarjeta form" onSubmit={busca}>
        {!varias ? (
          <div className="fila">
            <label>Giro
              <input list="giros" value={f.giro} onChange={e => cambia('giro', e.target.value)} required minLength={2}
                     placeholder="dentistas, taquerías, talleres…" />
              <datalist id="giros">{giros.map(g => <option key={g} value={g} />)}</datalist>
            </label>
            <label>Ciudad
              <input value={f.ciudad} onChange={e => cambia('ciudad', e.target.value)} required minLength={2}
                     placeholder="Tuxtepec, Oaxaca" />
            </label>
          </div>
        ) : (
          <>
            <div className="fila">
              <label>Giros <small>uno por renglón</small>
                <textarea rows={6} value={listaGiros} onChange={e => setListaGiros(e.target.value)} required
                          placeholder={'paneles solares\nelectricistas\nconstructoras'} />
              </label>
              <label>Ciudades <small>una por renglón, con su estado</small>
                <textarea rows={6} value={listaCiudades} onChange={e => setListaCiudades(e.target.value)} required
                          placeholder={'Tuxtepec, Oaxaca\nCórdoba, Veracruz'} />
              </label>
            </div>
            <div>
              <small className="tenue">Agregar ciudades rápido:</small>
              <div className="regiones">
                {Object.entries(regiones).map(([nombre, lista]) => (
                  <button type="button" key={nombre} className="chip boton" onClick={() => agregaCiudades(lista)}>+ {nombre}</button>
                ))}
                {listaCiudades && <button type="button" className="enlace" onClick={() => setListaCiudades('')}>Borrar ciudades</button>}
              </div>
            </div>
            <p className="nota">
              {combos > 0 ? <>Son <strong>{combos}</strong> búsquedas ({nG} giro{nG === 1 ? '' : 's'} × {nC} ciudad{nC === 1 ? '' : 'es'}).</> : 'Escribe al menos un giro y una ciudad.'}
              {combos > 40 && <strong className="rojo"> El máximo por tanda es 40.</strong>}
              {f.fuente === 'google' && combos > 0 && <> Usarán unas {consultas} consultas de Google{demo ? ` (te quedan ${Math.max(0, 100 - googleHoy)} hoy con la clave demo; en tandas se pide 1 página por búsqueda)` : ''}.</>}
              {f.fuente === 'osm' && combos > 1 && <> Con OpenStreetMap se hace una cada pocos segundos para no saturar el servicio gratuito.</>}
            </p>
          </>
        )}
        <fieldset>
          <legend>¿De dónde saco los negocios?</legend>
          <label className="opcion">
            <input type="radio" name="fuente" checked={f.fuente === 'google'} onChange={() => cambia('fuente', 'google')} />
            <span>
              <strong>Google Maps</strong>
              <small className="bloque">
                {aj?.google_tipo === 'completa'
                  ? 'Datos completos: teléfono, página web, horario, fotos y reseñas.'
                  : 'Clave demo: teléfono, página web y horario (sin fotos ni reseñas). Solo para pruebas, 100 consultas al día.'}
              </small>
            </span>
          </label>
          {f.fuente === 'google' && sinClave && <Aviso>Primero escribe tu clave de Google en <a href="#/ajustes">Ajustes</a>.</Aviso>}
          {f.fuente === 'google' && !sinClave && !(varias && demo) && (
            <label className="en-linea">Páginas de resultados (20 negocios cada una; cada página es una consulta)
              <select value={f.paginas} onChange={e => cambia('paginas', e.target.value)}>
                <option value="1">1 página (hasta 20)</option>
                <option value="2">2 páginas (hasta 40)</option>
                <option value="3">3 páginas (hasta 60)</option>
              </select>
            </label>
          )}
          <label className="opcion">
            <input type="radio" name="fuente" checked={f.fuente === 'osm'} onChange={() => cambia('fuente', 'osm')} />
            <span>
              <strong>OpenStreetMap</strong>
              <small className="bloque">Gratis y sin límite diario. Trae teléfono, página web y a veces correo, pero en ciudades chicas tiene menos negocios.</small>
            </span>
          </label>
        </fieldset>
        <button className="btn grande" disabled={enviando || corriendo || (f.fuente === 'google' && sinClave) || (varias && (combos === 0 || combos > 40))}>
          {enviando ? 'Buscando… (puede tardar unos segundos)' : varias ? `Hacer ${combos || ''} búsquedas` : 'Buscar negocios'}
        </button>
      </form>
      <Aviso tipo="error">{error}</Aviso>

      {trabajo && (
        <div className="tarjeta resultado" role="status">
          <h2>{corriendo ? 'Buscando…' : r ? `¡${r.nuevos} negocios nuevos!` : 'Búsqueda terminada'}</h2>
          <div className="barra-progreso" role="progressbar" aria-valuenow={trabajo.hechos} aria-valuemax={trabajo.total}>
            <span style={{ width: `${Math.round(100 * trabajo.hechos / Math.max(1, trabajo.total))}%` }} />
          </div>
          <p>{trabajo.mensaje}</p>
          {r && (
            <ul>
              <li>Encontrados: <strong>{r.encontrados}</strong> · nuevos: <strong>{r.nuevos}</strong></li>
              {r.repetidos > 0 && <li>Ya los tenías: {r.repetidos}</li>}
              {r.sin_telefono > 0 && <li>Sin teléfono válido: {r.sin_telefono}</li>}
              {r.fallidas?.length > 0 && <li>No se pudieron hacer: {r.fallidas.map(x => `${x.giro} en ${x.ciudad}`).join(', ')}</li>}
            </ul>
          )}
          <div className="botones">
            {corriendo && <button className="btn sec" onClick={() => post('/api/trabajo/parar')}>Detener</button>}
            {!corriendo && <a className="btn" href="#/fila">Ir a la fila de WhatsApp</a>}
            {!corriendo && <a className="btn sec" href="#/prospectos">Ver la lista</a>}
          </div>
        </div>
      )}

      {res && (
        <div className="tarjeta resultado" role="status">
          <h2>{res.nuevos ? `¡${res.nuevos} negocios nuevos!` : 'No hubo negocios nuevos'}</h2>
          <ul>
            <li>Encontrados: <strong>{res.encontrados}</strong></li>
            {res.repetidos > 0 && <li>Ya los tenías: {res.repetidos} (se actualizaron sus datos)</li>}
            {res.sin_telefono > 0 && <li>Sin teléfono válido: {res.sin_telefono} (no entran a la fila de WhatsApp)</li>}
            {res.cerrados > 0 && <li>Cerrados: {res.cerrados} (se ignoraron)</li>}
          </ul>
          <div className="botones">
            <a className="btn" href="#/fila">Ir a la fila de WhatsApp</a>
            <a className="btn sec" href={`#/prospectos?busqueda=${res.id}`}>Ver la lista</a>
          </div>
        </div>
      )}
    </section>
  )
}

import { useEffect, useRef, useState } from 'react'
import { getDogsLiveState } from '../api'
import {
  GROUPS, ageText, connectLive, fairText, markResumed, offText, priceText, receive, trapRows,
  view, watchResume,
} from '../dogsLive'
import styles from './DogsLivePage.module.css'

// Live dogs fair prices (`dogslive`, on Me). Only what was asked for: the race, the four fair
// prices (decimal only: Callum, 1 Dec 2026), the six traps' back and lay, how old the prices are, a
// "Dummy prices" label while the source is the dummy, and old prices greyed and marked. The
// sums are the Hub's; this page only shows them (dogsLive.js).
export default function DogsLivePage() {
  const [held, setHeld] = useState(null)
  const [connected, setConnected] = useState(false)
  const [now, setNow] = useState(() => Date.now())
  // Render's clock less the phone's, the best seen since the connection opened (dogsLive.js).
  const offset = useRef(null)

  useEffect(() => connectLive({
    poll: getDogsLiveState,
    onMessage: (msg) => {
      const h = receive(msg, Date.now(), offset.current)
      if (h) { offset.current = h.offsetMs; setHeld(h) }
    },
    onConnected: setConnected,
    onReset: () => { offset.current = null },
  }), [])

  // Back on screen: what is held was true when the phone put the page away, so it is old at
  // once, not when the next tick comes round, and until a new message arrives.
  useEffect(() => watchResume(() => {
    setNow(Date.now())
    setHeld(markResumed)
  }), [])

  // The age and the 5 s rule move with the clock, not only when a message lands.
  useEffect(() => {
    const t = setInterval(() => setNow(Date.now()), 500)
    return () => clearInterval(t)
  }, [])

  const { state, dummy, ageMs, stale } = view(held, { connected, now })

  return (
    <div className={`${styles.page} ${stale ? styles.stale : ''}`}>
      <div className={styles.race}>
        <span className={styles.track}>{state?.race?.track ?? '—'}</span>
        <span className={styles.off}>{offText(state?.race?.off)}</span>
      </div>
      <div className={styles.status}>
        {dummy && <span className={styles.dummy}>Dummy prices</span>}
        <span className={styles.age}>{ageText(ageMs)}</span>
        {stale && <span className={styles.old}>Old</span>}
      </div>
      <div className={styles.fairs}>
        {GROUPS.map(([key, label]) => {
          const f = state?.fair?.[key]
          return (
            <div key={key} className={styles.fair}>
              <span className={styles.label}>{label}</span>
              <span className={styles.decimal}>{fairText(f)}</span>
            </div>
          )
        })}
      </div>
      <table className={styles.traps}>
        <thead>
          <tr><th>Trap</th><th>Back</th><th>Lay</th></tr>
        </thead>
        <tbody>
          {trapRows(state).map(r => (
            <tr key={r.trap}>
              <td>{r.trap}</td>
              <td>{priceText(r.back)}</td>
              <td>{priceText(r.lay)}</td>
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  )
}

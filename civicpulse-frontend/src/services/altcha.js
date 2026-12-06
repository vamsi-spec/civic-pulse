// Auth plan A3: the proof-of-work check (ALTCHA format, self-hosted). After several failed sign-ins, or several SMS
// codes from one network, the server sends a challenge instead of an answer. This finds the number it asks for
// (about a second on a phone) and the request is sent again with the solution. Nothing for the person to do.
const enc = new TextEncoder()

async function sha256hex(text) {
  const buf = await crypto.subtle.digest('SHA-256', enc.encode(text))
  return Array.from(new Uint8Array(buf), (b) => b.toString(16).padStart(2, '0')).join('')
}

export async function solveChallenge(c) {
  if (!c || c.algorithm !== 'SHA-256' || !crypto?.subtle) return null
  for (let n = 0; n <= c.maxnumber; n += 1) {
    if (await sha256hex(`${c.salt}${n}`) === c.challenge) {
      return btoa(JSON.stringify({ algorithm: c.algorithm, challenge: c.challenge, number: n, salt: c.salt, signature: c.signature }))
    }
    if (n % 2000 === 1999) await new Promise((r) => setTimeout(r, 0)) // keep the page responsive
  }
  return null
}

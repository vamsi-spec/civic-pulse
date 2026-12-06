// Auth plan A4: passkeys with the browser's own WebAuthn API (no extra package). The server sends the options as
// JSON (binary values in base64url); the browser needs ArrayBuffers, and the answer goes back as JSON again.
const toBuf = (s) => {
  const b64 = s.replace(/-/g, '+').replace(/_/g, '/') + '==='.slice((s.length + 3) % 4)
  return Uint8Array.from(atob(b64), (c) => c.charCodeAt(0)).buffer
}
const toB64 = (buf) => btoa(String.fromCharCode(...new Uint8Array(buf))).replace(/\+/g, '-').replace(/\//g, '_').replace(/=+$/, '')
const creds = (list) => (list ?? []).map((c) => ({ ...c, id: toBuf(c.id) }))

export const passkeysSupported = () => typeof window !== 'undefined' && Boolean(window.PublicKeyCredential && navigator.credentials)

function friendly(err) {
  if (err?.name === 'NotAllowedError') return new Error('The passkey request was cancelled or timed out. Please try again.')
  if (err?.name === 'InvalidStateError') return new Error('This device already has a passkey for your account.')
  if (err?.name === 'SecurityError') return new Error('Passkeys only work on the CivicPulse address itself (HTTPS, or localhost).')
  return err
}

// options: what POST /api/auth/passkeys/options/ returned. Returns the credential JSON for POST /api/auth/passkeys/.
export async function createPasskey(options) {
  try {
    const cred = await navigator.credentials.create({
      publicKey: {
        ...options,
        challenge: toBuf(options.challenge),
        user: { ...options.user, id: toBuf(options.user.id) },
        excludeCredentials: creds(options.excludeCredentials),
      },
    })
    return {
      id: cred.id,
      rawId: toB64(cred.rawId),
      type: cred.type,
      authenticatorAttachment: cred.authenticatorAttachment ?? undefined,
      clientExtensionResults: cred.getClientExtensionResults?.() ?? {},
      response: {
        clientDataJSON: toB64(cred.response.clientDataJSON),
        attestationObject: toB64(cred.response.attestationObject),
        transports: cred.response.getTransports?.() ?? [],
      },
    }
  } catch (err) { throw friendly(err) }
}

// options: what POST /api/auth/login/passkey/options/ returned. Returns the assertion JSON for /api/auth/login/passkey/.
export async function signWithPasskey(options) {
  try {
    const cred = await navigator.credentials.get({
      publicKey: { ...options, challenge: toBuf(options.challenge), allowCredentials: creds(options.allowCredentials) },
    })
    const r = cred.response
    return {
      id: cred.id,
      rawId: toB64(cred.rawId),
      type: cred.type,
      authenticatorAttachment: cred.authenticatorAttachment ?? undefined,
      clientExtensionResults: cred.getClientExtensionResults?.() ?? {},
      response: {
        clientDataJSON: toB64(r.clientDataJSON),
        authenticatorData: toB64(r.authenticatorData),
        signature: toB64(r.signature),
        ...(r.userHandle ? { userHandle: toB64(r.userHandle) } : {}),
      },
    }
  } catch (err) { throw friendly(err) }
}

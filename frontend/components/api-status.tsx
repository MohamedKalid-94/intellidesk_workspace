'use client'

import { useEffect, useState } from 'react'

export function ApiStatus() {
  const [status, setStatus] = useState('checking...')

  useEffect(() => {
    fetch(`${process.env.NEXT_PUBLIC_API_URL}/health`)
      .then((r) => r.json())
      .then((d) => setStatus(d.status))
      .catch(() => setStatus('unreachable'))
  }, [])

  return <p className="text-sm text-slate-500">API: {status}</p>
}
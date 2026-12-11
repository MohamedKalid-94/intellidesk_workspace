import { ApiStatus } from '@/components/api-status'

export default function Home() {
  return (
    <main className="grid min-h-screen place-items-center">
      <div className="text-center">
        <h1 className="text-2xl font-semibold">IntelliDesk Workspace</h1>
        <ApiStatus />
      </div>
    </main>
  )
}
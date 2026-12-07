import { useState } from 'react'
import { Button } from '@/components/ui/button'
import { Card, CardContent, CardHeader, CardTitle } from '@/components/ui/card'
import { getRun } from '../api'
import { VOTE } from '../lib/vote'
import { useTwin } from '../store'
import { S } from '../strings.en'
import { REDUCED_MOTION } from '../theme'
import type { Neighborhood } from '../types'

export function VoteCard({ nb, neighborhoods }: { nb: Neighborhood; neighborhoods: Neighborhood[] }) {
  const vote = useTwin((s) => s.vote)
  const run = useTwin((s) => s.runs[nb.id] ?? null)
  const showVoteAlone = useTwin((s) => s.showVoteAlone)
  const askNeighbors = useTwin((s) => s.askNeighbors)
  const finishRun = useTwin((s) => s.finishRun)
  const cancelRun = useTwin((s) => s.cancelRun)
  const [error, setError] = useState<string | null>(null)
  if (nb.id !== VOTE.nid) return null
  const loading = vote === 'alone' && run?.status === 'running'

  async function showAlone() {
    setError(null)
    showVoteAlone(nb.id)
    try {
      await getRun(VOTE.alone.file)
      window.setTimeout(() => finishRun(nb.id, VOTE.alone.runId), REDUCED_MOTION ? 0 : 800)
    } catch (e) {
      cancelRun(nb.id, VOTE.alone.runId)
      setError(e instanceof Error ? e.message : String(e))
    }
  }

  const peers = neighborhoods.filter((n) => n.id !== nb.id).map((n) => n.id)

  return (
    <Card>
      <CardHeader>
        <CardTitle>{S.vote.title}</CardTitle>
      </CardHeader>
      <CardContent className="space-y-2">
        {vote !== 'alone' && vote !== 'network' && vote !== 'asking' && (
          <Button className="w-full" variant="secondary" onClick={showAlone}>
            {S.vote.show}
          </Button>
        )}
        {vote === 'alone' && run?.runId === VOTE.alone.runId && (
          <Button
            className="w-full"
            disabled={loading}
            onClick={() => askNeighbors(nb.id, peers, S.vote.noChange)}
          >
            {S.vote.ask}
          </Button>
        )}
        {(loading || vote === 'asking') && (
          <p role="status" className="animate-pulse motion-reduce:animate-none">
            {loading ? S.attack.running : S.vote.asking}
          </p>
        )}
        {error && (
          <p role="alert" className="text-sm text-red-700">
            {error}
          </p>
        )}
      </CardContent>
    </Card>
  )
}

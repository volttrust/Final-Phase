import { useState } from 'react'
import { Button } from '@astryxdesign/core/Button'
import { Card } from '@astryxdesign/core/Card'
import { Heading } from '@astryxdesign/core/Heading'
import { ProgressBar } from '@astryxdesign/core/ProgressBar'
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
    <Card padding={3}>
      <div className="flex flex-col gap-2">
        <Heading level={3}>{S.vote.title}</Heading>
        {vote !== 'alone' && vote !== 'network' && vote !== 'asking' && (
          <Button variant="secondary" width="100%" label={S.vote.show} onClick={() => void showAlone()} />
        )}
        {vote === 'alone' && run?.runId === VOTE.alone.runId && (
          <Button
            variant="primary"
            width="100%"
            label={S.vote.ask}
            isDisabled={loading}
            onClick={() => askNeighbors(nb.id, peers, S.vote.noChange)}
          />
        )}
        {(loading || vote === 'asking') && (
          <div role="status">
            <ProgressBar isIndeterminate label={loading ? S.attack.running : S.vote.asking} />
          </div>
        )}
        {error && (
          <p role="alert" className="text-red-700">
            {error}
          </p>
        )}
      </div>
    </Card>
  )
}

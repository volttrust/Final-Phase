/** "The vote": two recorded runs of the same attack on Neighborhood 1, alone and with the other neighborhoods. */
export const VOTE = {
  nid: 'n1',
  alone: { runId: 'vote-alone', file: 'runs/n1/vote_alone.json' },
  network: { runId: 'vote-network', file: 'runs/n1/vote_network.json' },
} as const

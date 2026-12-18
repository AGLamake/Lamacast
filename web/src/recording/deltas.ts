import type { Frame, Json, PlayerRow, SessionRow } from './types'

type Triple = [number, number, number]

/** Rebuilds frames from key and frame rows; use a fresh decoder for every chunk. */
export class FrameDecoder {
  private session: Json = {}
  private players = new Map<number, Json>()

  constructor(private readonly scale: number) {}

  /** The frame after this row; throws on a row that does not fit. */
  apply(row: Json): Frame {
    if (row.k === 'key') {
      this.session = { ...(row.s as Json) }
      this.players = new Map(
        Object.entries(row.p as Record<string, Json>).map(([n, fields]) => [
          Number(n),
          { ...fields },
        ]),
      )
    } else {
      Object.assign(this.session, row.s ?? {})
      for (const [n, fields] of Object.entries((row.p ?? {}) as Record<string, Json>)) {
        const player = this.players.get(Number(n)) ?? {}
        this.players.set(Number(n), Object.assign(player, fields))
      }
      this.move((row.m ?? []) as number[])
      for (const n of (row.l ?? []) as number[]) {
        if (!this.players.delete(n)) throw new Error('unknown player left')
      }
    }
    return this.frame(row.t as number)
  }

  private move(moves: number[]): void {
    for (let i = 0; i < moves.length; i += 4) {
      const player = this.players.get(moves[i])
      const pos = player?.pos as Triple | null | undefined
      if (!player || !pos) throw new Error('move of a player without a position')
      player.pos = [pos[0] + moves[i + 1], pos[1] + moves[i + 2], pos[2] + moves[i + 3]]
    }
  }

  private frame(t: number): Frame {
    const unique = new Map<string, PlayerRow>()
    for (const fields of this.players.values()) {
      const pos = fields.pos as Triple | null
      const row = {
        ...fields,
        pos: pos && (pos.map((v) => v * this.scale) as Triple),
      } as unknown as PlayerRow
      unique.set(row.id, row) // a player listed twice keeps the last entry, as in the Python reader
    }
    const players = [...unique.values()]
    return { t, session: { ...this.session } as unknown as SessionRow, players }
  }
}

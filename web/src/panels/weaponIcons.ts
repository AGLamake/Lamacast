const files = import.meta.glob('../../assets/icons/weapons/*.png', {
  query: '?url',
  import: 'default',
  eager: true,
}) as Record<string, string>

/** Letters and digits only, so "PPSH 41 W DRUM", "PPSH 41 WDRUM" and "ppsh41wdrum" are one name. */
function squash(name: string): string {
  return name.toLowerCase().replace(/[^a-z0-9]/g, '')
}

const urls = new Map(
  Object.entries(files).map(([path, url]) => [
    squash(path.split('/').pop()!.replace('.png', '')),
    url,
  ]),
)

/** The picture of a weapon as the game draws it in its kill feed, or null when we have none. */
export function weaponIcon(id: string, name = ''): string | null {
  return urls.get(squash(id)) ?? (name ? (urls.get(squash(name)) ?? null) : null)
}

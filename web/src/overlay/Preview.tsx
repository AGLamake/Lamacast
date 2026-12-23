import { useEffect, useRef, useState } from 'react'
import { useTranslation } from 'react-i18next'

interface Props {
  src: string
  width: number
  height: number
}

/** How much to shrink a page of `width` × `height` to fit into the element of `ref`. */
function useScale(width: number, height: number) {
  const ref = useRef<HTMLDivElement>(null)
  const [box, setBox] = useState({ width: 0, height: 0 })
  useEffect(() => {
    const element = ref.current!
    const observer = new ResizeObserver(() =>
      setBox({ width: element.clientWidth, height: element.clientHeight }),
    )
    observer.observe(element)
    return () => observer.disconnect()
  }, [])
  const fits = Math.min(box.width / width, box.height / height, 1)
  return [ref, fits || 1] as const
}

/** The overlay page itself, as large as the browser source in OBS, shrunk to the room there is. */
export function Preview({ src, width, height }: Props) {
  const { t } = useTranslation()
  const [ref, scale] = useScale(width, height)
  return (
    <div ref={ref} className="min-h-0 flex-1 overflow-hidden">
      <div
        className="overflow-hidden outline-1 outline-line bg-[repeating-conic-gradient(#3a4452_0_25%,#2c3541_0_50%)] bg-size-[24px_24px]"
        style={{ width: width * scale, height: height * scale }}
      >
        {/* A change of the token alone would not load the page again, hence the key. */}
        <iframe
          key={src}
          src={src}
          title={t('setup.preview')}
          className="origin-top-left border-0"
          style={{ width, height, transform: `scale(${scale})` }}
        />
      </div>
    </div>
  )
}

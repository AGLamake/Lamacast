import { fireEvent, render, screen, waitFor } from '@testing-library/react'
import { I18nextProvider } from 'react-i18next'
import { saveFile } from '../file/save'
import i18n from '../i18n'
import { VideoExport } from './VideoExport'
import { UnsupportedError, encodeVideo } from './encode'
import type { Shot } from './film'

vi.mock('../file/save', async (original) => ({
  ...(await original<typeof import('../file/save')>()),
  saveFile: vi.fn(),
}))
vi.mock('./encode', () => ({ encodeVideo: vi.fn(), UnsupportedError: class extends Error {} }))

const encode = vi.mocked(encodeVideo)
const video = { content: new Blob(['video']), extension: 'mp4' as const }

function show({ time = 5000, ready = true } = {}) {
  const onWorking = vi.fn()
  const shown = render(
    <I18nextProvider i18n={i18n}>
      <VideoExport
        name="foy.lcast"
        duration={600_000}
        time={time}
        shoot={ready ? () => ({ view: null }) as Shot : null}
        onWorking={onWorking}
      />
    </I18nextProvider>,
  )
  return { ...shown, onWorking }
}

const start = () => screen.getByRole('button', { name: 'Make the video' })
const type = (label: string, value: string) =>
  fireEvent.change(screen.getByRole('textbox', { name: label }), { target: { value } })

beforeEach(async () => {
  vi.resetAllMocks()
  await i18n.changeLanguage('en')
})

describe('VideoExport', () => {
  it('offers the minute after the slider, or the last one at the end of the match', () => {
    const { unmount } = show()
    expect(screen.getByRole('textbox', { name: 'From' })).toHaveValue('0:00:05')
    expect(screen.getByRole('textbox', { name: 'To' })).toHaveValue('0:01:05')
    unmount()
    show({ time: 600_000 })
    expect(screen.getByRole('textbox', { name: 'From' })).toHaveValue('0:09:00')
    expect(screen.getByRole('textbox', { name: 'To' })).toHaveValue('0:10:00')
  })

  it('saves the chosen part at the chosen speed and size', async () => {
    encode.mockResolvedValue(video)
    const { onWorking } = show({ time: 90_000 })
    type('From', '1:00')
    fireEvent.click(screen.getByRole('button', { name: 'To: Take the time of the slider' }))
    fireEvent.change(screen.getByRole('combobox', { name: 'Video speed' }), {
      target: { value: '2' },
    })
    fireEvent.change(screen.getByRole('combobox', { name: 'Size' }), { target: { value: '720' } })
    expect(screen.getByText('Length: 0:00:15')).toBeInTheDocument()
    fireEvent.click(start())

    const file = 'foy 0-01-00 - 0-01-30.mp4'
    expect(await screen.findByRole('status')).toHaveTextContent(file)
    expect(saveFile).toHaveBeenCalledWith(video.content, file)
    const { height, times } = encode.mock.calls[0][0]
    expect(height).toBe(720)
    expect(times).toHaveLength(450)
    expect(times[0]).toBe(60_000)
    expect(onWorking.mock.calls).toEqual([[true], [false]])
  })

  it('asks for a better range and does not start', () => {
    show()
    type('To', '0:00:01')
    expect(screen.getByText(/Choose a start and an end/)).toBeInTheDocument()
    expect(start()).toBeDisabled()
  })

  it('waits until the recording has been read', () => {
    show({ ready: false })
    expect(start()).toBeDisabled()
  })

  it('shows the progress and saves nothing once cancelled', async () => {
    encode.mockImplementation(({ onProgress, signal }) => {
      onProgress(0.5)
      return new Promise((_, fail) =>
        signal.addEventListener('abort', () => fail(new DOMException('', 'AbortError'))),
      )
    })
    show()
    fireEvent.click(start())
    expect(await screen.findByText('50%')).toBeInTheDocument()
    fireEvent.click(screen.getByRole('button', { name: 'Cancel' }))
    await waitFor(() => expect(start()).toBeEnabled())
    expect(screen.queryByRole('alert')).toBeNull()
    expect(saveFile).not.toHaveBeenCalled()
  })

  it('stops when the viewer is closed', async () => {
    encode.mockReturnValue(new Promise(() => {}))
    const { unmount } = show()
    fireEvent.click(start())
    await waitFor(() => expect(encode).toHaveBeenCalled())
    unmount()
    expect(encode.mock.calls[0][0].signal.aborted).toBe(true)
  })

  it.each([
    [new UnsupportedError(), 'cannot make videos'],
    [new Error('out of memory'), 'could not be made'],
  ])('says why there is no video', async (error, message) => {
    encode.mockRejectedValue(error)
    show()
    fireEvent.click(start())
    expect(await screen.findByRole('alert')).toHaveTextContent(message)
  })
})

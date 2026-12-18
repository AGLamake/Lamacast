import { render, screen } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { I18nextProvider } from 'react-i18next'
import { App } from './App'
import i18n from './i18n'

function renderApp() {
  return render(
    <I18nextProvider i18n={i18n}>
      <App />
    </I18nextProvider>,
  )
}

describe('App', () => {
  beforeEach(async () => {
    localStorage.clear()
    await i18n.changeLanguage('en')
  })

  it('shows the title and the tagline', () => {
    renderApp()
    expect(screen.getByRole('heading', { name: 'Lamacast' })).toBeInTheDocument()
    expect(screen.getByText('Live map and match replays for Hell Let Loose')).toBeInTheDocument()
  })

  it('switches to Russian and back, and remembers the choice', async () => {
    const user = userEvent.setup()
    renderApp()
    await user.click(screen.getByRole('button', { name: 'ru' }))
    expect(screen.getByText('Живая карта и реплеи матчей Hell Let Loose')).toBeInTheDocument()
    expect(document.documentElement.lang).toBe('ru')
    expect(localStorage.getItem('lamacast.language')).toBe('ru')
    await user.click(screen.getByRole('button', { name: 'en' }))
    expect(screen.getByText('Live map and match replays for Hell Let Loose')).toBeInTheDocument()
  })

  it('marks the current language as pressed', () => {
    renderApp()
    expect(screen.getByRole('button', { name: 'en' })).toHaveAttribute('aria-pressed', 'true')
    expect(screen.getByRole('button', { name: 'ru' })).toHaveAttribute('aria-pressed', 'false')
  })
})

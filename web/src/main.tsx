import { createRoot } from 'react-dom/client'
// Fonts ship with the app (SIL OFL 1.1), so the page makes no request to a font service.
import '@fontsource-variable/inter/wght.css'
import '@fontsource/ibm-plex-sans/500.css'
import '@fontsource/ibm-plex-sans/600.css'
import './styles.css'
import App from './App'
createRoot(document.getElementById('root')!).render(<App />)

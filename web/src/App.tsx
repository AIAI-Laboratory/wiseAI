import { StudioPage } from './features/studio/StudioPage'
import { studioApi } from './api/client'

function App() {
  return <StudioPage api={studioApi} />
}

export default App

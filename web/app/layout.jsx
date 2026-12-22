import './style.css'
import Enhance from './enhance'

export const metadata = { title: 'Framefeed' }

export default function Layout({ children }) {
  return <html lang="en">
    <body>
      <Enhance />
      {children}
    </body>
  </html>
}

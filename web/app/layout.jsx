import './style.css'
import { site } from './site'

export const metadata = { metadataBase: site, title: 'Framefeed' }
export const viewport = { themeColor: '#faf9f5' }

export default function Layout({ children }) {
  return <html lang="en">
    <body>{children}</body>
  </html>
}

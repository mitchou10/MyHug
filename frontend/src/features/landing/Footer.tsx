import type { ReactNode } from 'react'
import { Container } from '@/components/Container'

interface FooterProps {
  children: string
  /** Links shown after the text: contact... */
  links?: ReactNode
}

export function Footer({ children, links }: FooterProps) {
  return (
    <footer className="border-t py-8">
      <Container className="flex flex-col items-center gap-2 text-sm text-muted-foreground sm:flex-row sm:justify-center sm:gap-6">
        <span>{children}</span>
        {links}
      </Container>
    </footer>
  )
}

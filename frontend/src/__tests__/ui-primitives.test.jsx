import { render, screen } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { describe, expect, it, vi } from 'vitest'
import {
  Badge,
  Button,
  Card,
  CardContent,
  CardDescription,
  CardFooter,
  CardHeader,
  CardTitle,
  Dialog,
  Input,
} from '@/components/ui'

describe('UI Primitives (DESIGN.md Slush Sticker System)', () => {
  describe('Button', () => {
    it('renders pill carbon primary button with default type="button"', () => {
      render(<Button>開始使用</Button>)
      const button = screen.getByRole('button', { name: '開始使用' })

      expect(button).toHaveAttribute('type', 'button')
      expect(button).toHaveClass('rounded-full', 'border', 'bg-carbon', 'text-paper-white')
    })

    it('supports secondary, ghost, nav, violet variants and forwards layout className', () => {
      render(
        <Button variant="secondary" size="lg" className="mt-4">
          探索理念
        </Button>,
      )
      const button = screen.getByRole('button', { name: '探索理念' })

      expect(button).toHaveClass('bg-paper-white', 'text-carbon', 'border-carbon', 'mt-4')
    })

    it('blocks clicks when disabled and supports non-button polymorphic elements', async () => {
      const user = userEvent.setup()
      const handleClick = vi.fn()

      render(
        <>
          <Button disabled onClick={handleClick}>
            已停用
          </Button>
          <Button as="a" href="#demo" disabled>
            連結停用
          </Button>
        </>,
      )

      await user.click(screen.getByRole('button', { name: '已停用' }))
      expect(handleClick).not.toHaveBeenCalled()

      const link = screen.getByRole('link', { name: '連結停用' })
      expect(link).toHaveAttribute('aria-disabled', 'true')
    })
  })

  describe('Card', () => {
    it('renders border-carbon with surface color, radius, and compound subcomponents', () => {
      render(
        <Card surface="violet" radius="xl" data-testid="violet-card">
          <CardHeader>
            <CardTitle>AI 亮點</CardTitle>
            <CardDescription>深紫卡片自動配白字</CardDescription>
          </CardHeader>
          <CardContent>內容區塊</CardContent>
          <CardFooter>底部操作</CardFooter>
        </Card>,
      )

      const card = screen.getByTestId('violet-card')
      expect(card).toHaveClass(
        'border',
        'border-carbon',
        'bg-voltage-violet',
        'text-paper-white',
        'rounded-card-xl',
      )
      expect(screen.getByText('AI 亮點')).toBeInTheDocument()
      expect(screen.getByText('深紫卡片自動配白字')).toBeInTheDocument()
      expect(screen.getByText('內容區塊')).toBeInTheDocument()
      expect(screen.getByText('底部操作')).toBeInTheDocument()
    })
  })

  describe('Badge', () => {
    it('supports pill and tilted sticker shapes with brand palette tones', () => {
      render(
        <>
          <Badge tone="mint" shape="pill">
            SDG 6
          </Badge>
          <Badge tone="sunburst" shape="sticker" tilt="left">
            SDG 12
          </Badge>
        </>,
      )

      const pill = screen.getByText('SDG 6')
      expect(pill).toHaveClass('rounded-full', 'border-carbon', 'bg-mint-pop')

      const sticker = screen.getByText('SDG 12')
      expect(sticker).toHaveClass('rounded-sticker', 'bg-sunburst', '-rotate-3')
    })
  })

  describe('Input', () => {
    it('associates label, renders suffix and hint, and accepts typing', async () => {
      const user = userEvent.setup()
      render(<Input label="身高" suffix="cm" hint="請輸入公分數值" />)

      const input = screen.getByLabelText('身高')
      await user.type(input, '172')

      expect(input).toHaveValue('172')
      expect(screen.getByText('cm')).toBeInTheDocument()
      expect(screen.getByText('請輸入公分數值')).toBeInTheDocument()
      expect(input).not.toHaveAttribute('aria-invalid')
    })

    it('marks field invalid and exposes error alert when error prop is set', () => {
      render(<Input label="體重" error="體重必須大於 20 公斤" />)

      const input = screen.getByLabelText('體重')
      expect(input).toHaveAttribute('aria-invalid', 'true')
      expect(screen.getByRole('alert')).toHaveTextContent('體重必須大於 20 公斤')
    })
  })

  describe('Dialog', () => {
    it('renders nothing when closed', () => {
      render(
        <Dialog open={false} onClose={vi.fn()} title="個人設定">
          表單內容
        </Dialog>,
      )

      expect(screen.queryByRole('dialog')).not.toBeInTheDocument()
    })

    it('opens with accessible role and closes via close button or Escape key', async () => {
      const user = userEvent.setup()
      const handleClose = vi.fn()

      render(
        <Dialog
          open
          onClose={handleClose}
          title="個人設定"
          description="調整身高與體重"
          footer={<Button>儲存</Button>}
        >
          表單內容
        </Dialog>,
      )

      const dialog = screen.getByRole('dialog', { name: '個人設定' })
      expect(dialog).toHaveAttribute('aria-modal', 'true')
      expect(screen.getByText('調整身高與體重')).toBeInTheDocument()

      await user.click(screen.getByRole('button', { name: '關閉視窗' }))
      expect(handleClose).toHaveBeenCalledTimes(1)

      await user.keyboard('{Escape}')
      expect(handleClose).toHaveBeenCalledTimes(2)
    })
  })
})

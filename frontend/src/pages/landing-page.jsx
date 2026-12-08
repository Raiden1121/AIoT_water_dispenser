import { useEffect, useRef } from 'react'
import {
  Activity,
  ArrowRight,
  Bot,
  Cpu,
  Droplets,
  ScanFace,
  ShieldCheck,
  Sparkles,
} from 'lucide-react'
import { Link } from 'react-router-dom'
import { RibbonGraphic } from '@/components/brand/ribbon-graphic'
import { SdgIconSticker } from '@/components/brand/sdg-sticker'
import {
  Badge,
  Button,
  Card,
  CardContent,
  CardDescription,
  CardFooter,
  CardHeader,
  CardTitle,
} from '@/components/ui'

const WORKFLOW_STEPS = [
  {
    step: 'STEP 01',
    badgeTone: 'sunburst',
    surface: 'sky',
    icon: Cpu,
    title: 'PIR 靠近喚醒與待機節能',
    description:
      '平時於 2.8 吋 SPI LCD 顯示「小水滴」待機畫面並關閉鏡頭；當 PIR 紅外線偵測有人靠近才即時喚醒相機，兼顧隱私與節能。',
  },
  {
    step: 'STEP 02',
    badgeTone: 'mint',
    surface: 'white',
    icon: ScanFace,
    title: 'YuNet + SFace 專屬人臉識別',
    description:
      '於 Raspberry Pi 5 邊緣端即時執行人臉偵測與特徵比對，穩定確認單一已註冊組員後鎖定本次取水身分，陌生人或多人不誤觸。',
  },
  {
    step: 'STEP 03',
    badgeTone: 'blue',
    surface: 'mint',
    icon: ShieldCheck,
    title: '杯位確認與超音波防溢停水',
    description:
      '結合 E18-D80NK 杯位感測、HC-SR04 超音波液位與 YF-S401 水流量計，杯子放妥才出水、滿水位或移杯即刻斷泵並精算取水量（mL）。',
  },
  {
    step: 'STEP 04',
    badgeTone: 'violet',
    surface: 'lavender',
    icon: Bot,
    title: '雲端數據圖表與 Azure AI 顧問',
    description:
      '每次取水事件自動寫入個人資料庫，視覺化呈現近 7 天趨勢與四時段分佈，並結合身高體重由 Azure OpenAI 提供個人化補水建議。',
  },
]

const SDG_CARDS = [
  {
    goal: 3,
    code: 'SDG 03',
    tilt: 'left',
    badgeTone: 'ember',
    surface: 'white',
    title: '良好健康與福祉',
    subtitle: 'Good Health and Well-Being',
    description:
      '將抽象的「多喝水」轉化為可追蹤的個人數據：依身高體重計算每日建議飲水量，分析早、午、晚、夜補水節奏，由 AI 提醒規律飲水、減少缺水疲勞。',
    highlight: '個人化目標 × 四時段健康補水診斷',
  },
  {
    goal: 6,
    code: 'SDG 06',
    tilt: 'right',
    badgeTone: 'blue',
    surface: 'sky',
    title: '淨水及衛生',
    subtitle: 'Clean Water and Sanitation',
    description:
      '透過無接觸人臉識別與超音波水位防溢控制，減少公共飲水機按鍵交叉接觸與溢水積水問題，結合異常無流量保護，守護乾淨衛生的校園飲水點。',
    highlight: '無接觸感應取水 × 防溢流安全保護',
  },
  {
    goal: 12,
    code: 'SDG 12',
    tilt: 'left',
    badgeTone: 'sunburst',
    surface: 'white',
    title: '責任消費及生產',
    subtitle: 'Responsible Consumption & Production',
    description:
      '飲水機必須由紅外線感測確認自備環保杯到位才會啟動給水，並透過累積取水量數據回饋，鼓勵日常使用隨行杯取代一次性瓶裝水消耗。',
    highlight: '自備環保杯感測給水 × 減少一次性塑瓶',
  },
]

function waveOffset(scrollY, phase, amplitude, frequency) {
  return amplitude * (Math.sin(scrollY * frequency + phase) - Math.sin(phase))
}

function normalizeZero(value) {
  return value === 0 ? 0 : value
}

export function LandingPage() {
  const heroRef = useRef(null)
  const sdgSectionRef = useRef(null)

  useEffect(() => {
    if (typeof window === 'undefined') {
      return undefined
    }
    const reducedMotion =
      typeof window.matchMedia === 'function' &&
      window.matchMedia('(prefers-reduced-motion: reduce)').matches
    if (reducedMotion) {
      return undefined
    }

    let rafId = null

    function applyScrollWave() {
      rafId = null
      const y = Math.max(0, window.scrollY || 0)

      const heroEl = heroRef.current
      if (heroEl) {
        const p1y = normalizeZero(waveOffset(y, 0, 10, 0.032))
        const p1r = normalizeZero(waveOffset(y, 0, 3.2, 0.025))
        const p2y = normalizeZero(waveOffset(y, 1.4, 10, 0.032))
        const p2r = normalizeZero(waveOffset(y, 1.4, 3.2, 0.025))
        const p3y = normalizeZero(waveOffset(y, 2.8, 10, 0.032))
        const p3r = normalizeZero(waveOffset(y, 2.8, 3.2, 0.025))

        heroEl.style.setProperty('--pill-1-y', `${p1y.toFixed(2)}px`)
        heroEl.style.setProperty('--pill-1-r', `${p1r.toFixed(2)}deg`)
        heroEl.style.setProperty('--pill-2-y', `${p2y.toFixed(2)}px`)
        heroEl.style.setProperty('--pill-2-r', `${p2r.toFixed(2)}deg`)
        heroEl.style.setProperty('--pill-3-y', `${p3y.toFixed(2)}px`)
        heroEl.style.setProperty('--pill-3-r', `${p3r.toFixed(2)}deg`)

        const heroShiftX = normalizeZero(-((y * 0.9) % 800))
        const heroShiftY = normalizeZero(7 * Math.sin(y * 0.024))
        heroEl.style.setProperty('--ribbon-x', `${heroShiftX.toFixed(2)}px`)
        heroEl.style.setProperty('--ribbon-y', `${heroShiftY.toFixed(2)}px`)
      }

      const sdgEl = sdgSectionRef.current
      if (sdgEl) {
        const sdgShiftX = normalizeZero(-((y * 0.45) % 800))
        const sdgShiftY = normalizeZero(5 * Math.sin(y * 0.02 + 0.8))
        sdgEl.style.setProperty('--ribbon-x', `${sdgShiftX.toFixed(2)}px`)
        sdgEl.style.setProperty('--ribbon-y', `${sdgShiftY.toFixed(2)}px`)
      }
    }

    function handleScroll() {
      if (rafId !== null) {
        return
      }
      rafId = window.requestAnimationFrame(applyScrollWave)
    }

    applyScrollWave()
    window.addEventListener('scroll', handleScroll, { passive: true })

    return () => {
      window.removeEventListener('scroll', handleScroll)
      if (rafId !== null) {
        window.cancelAnimationFrame(rafId)
      }
    }
  }, [])

  return (
    <main>
      {/* Band 1: Sky Wash Hero Section */}
      <section ref={heroRef} className="overflow-hidden border-b border-carbon bg-sky-wash">
        <div className="mx-auto max-w-7xl px-6 pt-8 pb-0 sm:pt-12 sm:pb-0">
          <div className="flex flex-col items-center text-center">
            <div className="mb-5 flex flex-wrap items-center justify-center gap-3">
              <span className="inline-block scroll-wave-pill-1">
                <Badge tone="sunburst" shape="sticker" tilt="left" size="lg">
                  <Sparkles className="size-4" aria-hidden="true" />
                  Raspberry Pi 5 · Edge AIoT
                </Badge>
              </span>
              <span className="inline-block scroll-wave-pill-2">
                <Badge tone="mint" shape="sticker" tilt="right" size="lg">
                  <ScanFace className="size-4" aria-hidden="true" />
                  YuNet + SFace 人臉識別
                </Badge>
              </span>
              <span className="inline-block scroll-wave-pill-3">
                <Badge tone="lavender" shape="pill" size="lg">
                  Azure OpenAI 智慧補水顧問
                </Badge>
              </span>
            </div>

            <h1 className="font-display leading-sculptural text-4xl tracking-tight text-carbon uppercase sm:text-7xl md:text-8xl lg:text-9xl">
              <span className="block">WATER</span>
              <span className="block">DROP AIOT</span>
            </h1>
          </div>
        </div>

        {/* Dedicated full-bleed ribbon strip in flow — edge-to-edge, snug spacing without text collision */}
        <div className="-my-3 w-full overflow-hidden sm:-my-6">
          <RibbonGraphic variant="hero" />
        </div>

        <div className="mx-auto max-w-7xl px-6 pt-0 pb-12 sm:pt-0 sm:pb-16">
          <div className="flex flex-col items-center text-center">
            <Card surface="white" radius="lg" padding="md" className="max-w-3xl">
              <p className="text-base font-medium leading-relaxed text-carbon sm:text-lg">
                把「靠近喚醒、人臉辨識、防溢定量出水」與「個人化健康飲水 AI 分析」結合進日常飲水機——拿起你的隨行環保杯，讓每一口補水都被精準守護與溫柔記錄。
              </p>
            </Card>

            <div className="mt-6 flex flex-wrap items-center justify-center gap-3">
              <Button as={Link} to="/dashboard" variant="primary" size="lg">
                進入飲水儀表板
                <ArrowRight className="size-4" aria-hidden="true" />
              </Button>
              <Button as="a" href="#sdgs-section" variant="secondary" size="lg">
                探索 SDGs 永續理念
              </Button>
              <Button as={Link} to="/status" variant="ghost" size="lg">
                <Activity className="size-4" aria-hidden="true" />
                API 狀態檢查
              </Button>
            </div>
          </div>

          <div className="mt-12 grid gap-4 sm:grid-cols-3">
            <Card surface="white" radius="lg" padding="md" className="flex flex-col justify-between">
              <div className="flex items-center justify-between gap-2">
                <span className="text-xs font-extrabold tracking-wider uppercase">
                  IDENTITY ISOLATION
                </span>
                <Badge tone="blue" size="sm">
                  3 Users
                </Badge>
              </div>
              <p className="mt-3 text-2xl font-extrabold tabular-nums">
                專屬組員帳號隔離
              </p>
              <p className="mt-1 text-xs font-medium text-carbon/75">
                臉部辨識 ID 對應獨立個人帳戶，僅本人可檢視紀錄與身體數值。
              </p>
            </Card>

            <Card surface="sunburst" radius="lg" padding="md" className="flex flex-col justify-between">
              <div className="flex items-center justify-between gap-2">
                <span className="text-xs font-extrabold tracking-wider uppercase">
                  SAFETY SENSORS
                </span>
                <Badge tone="carbon" size="sm">
                  Fail-Closed
                </Badge>
              </div>
              <p className="mt-3 text-2xl font-extrabold tabular-nums">
                四重感測防溢保護
              </p>
              <p className="mt-1 text-xs font-medium text-carbon/80">
                PIR 靠近、E18 杯位、HC-SR04 水位與 YF-S401 流量計把關。
              </p>
            </Card>

            <Card surface="violet" radius="lg" padding="md" className="flex flex-col justify-between">
              <div className="flex items-center justify-between gap-2">
                <span className="text-xs font-extrabold tracking-wider uppercase">
                  AI GUARDRAIL
                </span>
                <Badge tone="mint" size="sm">
                  Azure AI
                </Badge>
              </div>
              <p className="mt-3 text-2xl font-extrabold tabular-nums">
                個人化補水分析顧問
              </p>
              <p className="mt-1 text-xs font-medium text-paper-white/85">
                依身高體重與近 7 天飲水時段診斷，內建LLM專注健康飲水服務。
              </p>
            </Card>
          </div>
        </div>
      </section>

      {/* Band 2: Paper White — Project Concept & 4-Step Workflow */}
      <section className="border-b border-carbon bg-paper-white">
        <div className="mx-auto max-w-7xl px-6 py-16 sm:py-20">
          <div className="flex flex-col gap-4 md:flex-row md:items-end md:justify-between">
            <div className="space-y-3">
              <Badge tone="blue" shape="sticker" tilt="left">
                <Droplets className="size-3.5" aria-hidden="true" />
                PROJECT CONCEPT · 專案理念
              </Badge>
              <h2 className="text-3xl font-extrabold tracking-tight sm:text-5xl">
                為什麼我們打造「小水滴」？
              </h2>
            </div>
            <p className="max-w-xl text-sm font-medium leading-relaxed text-carbon/80 sm:text-base">
              忙碌的校園生活中，多數人常等到口渴才猛灌水，也不清楚自己一天究竟喝了多少毫升。小水滴讓傳統飲水機升級為能認得你、防溢水並主動關心健康的智慧夥伴。
            </p>
          </div>

          <div className="mt-10 grid gap-6 md:grid-cols-2 lg:grid-cols-4">
            {WORKFLOW_STEPS.map((item) => {
              const IconComponent = item.icon
              return (
                <Card
                  key={item.step}
                  surface={item.surface}
                  radius="lg"
                  className="flex flex-col justify-between"
                >
                  <div>
                    <CardHeader>
                      <Badge tone={item.badgeTone} shape="sticker">
                        {item.step}
                      </Badge>
                      <span className="inline-flex size-10 items-center justify-center rounded-full border border-carbon bg-paper-white">
                        <IconComponent className="size-5 text-carbon" aria-hidden="true" />
                      </span>
                    </CardHeader>
                    <CardTitle className="mt-2">{item.title}</CardTitle>
                    <CardDescription className="mt-3">
                      {item.description}
                    </CardDescription>
                  </div>
                </Card>
              )
            })}
          </div>
        </div>
      </section>

      {/* Band 3: Concrete Gray — SDGs Sustainable Impact */}
      <section id="sdgs-section" ref={sdgSectionRef} className="overflow-hidden bg-concrete-gray">
        {/* Dedicated full-bleed ribbon strip above SDGs title — edge-to-edge, snug spacing */}
        <div className="-mb-2 w-full overflow-hidden pt-2 sm:-mb-4">
          <RibbonGraphic variant="band" />
        </div>

        <div className="mx-auto max-w-7xl px-6 pt-2 pb-16 sm:pt-3 sm:pb-20">
          <div className="flex flex-col items-start justify-between gap-6 md:flex-row md:items-end">
            <div className="space-y-3">
              <div className="flex flex-wrap items-center gap-3">
                <Badge tone="carbon" size="lg">
                  UN SUSTAINABLE DEVELOPMENT GOALS
                </Badge>
                <Badge tone="mint" shape="sticker" tilt="right">
                  永續校園實踐
                </Badge>
              </div>
              <h2 className="font-display leading-sculptural text-4xl tracking-tight text-carbon uppercase sm:text-6xl lg:text-7xl">
                SDGs IN EVERY DROP
              </h2>
              <p className="max-w-3xl text-base font-bold text-carbon">
                「小水滴」緊扣聯合國永續發展目標，從個人健康補水、公共飲水衛生到源頭減少瓶裝水塑膠垃圾。
              </p>
            </div>

            <SdgIconSticker goal="wheel" size="md" tilt="right" />
          </div>

          <div className="mt-12 grid gap-6 lg:grid-cols-3">
            {SDG_CARDS.map((item) => (
              <Card
                key={item.goal}
                surface={item.surface}
                radius="xl"
                padding="lg"
                className="flex flex-col justify-between"
              >
                <div>
                  <div className="flex items-start justify-between gap-4">
                    <SdgIconSticker goal={item.goal} size="lg" tilt={item.tilt} />
                    <Badge tone={item.badgeTone} shape="sticker">
                      {item.code}
                    </Badge>
                  </div>

                  <div className="mt-6 space-y-1">
                    <CardTitle size="lg">{item.title}</CardTitle>
                    <p className="text-xs font-extrabold tracking-wider text-carbon/65 uppercase">
                      {item.subtitle}
                    </p>
                  </div>

                  <CardContent className="mt-4">
                    <p className="text-sm font-medium leading-relaxed text-carbon/90">
                      {item.description}
                    </p>
                  </CardContent>
                </div>

                <CardFooter divider>
                  <Badge tone="lavender" size="sm">
                    {item.highlight}
                  </Badge>
                </CardFooter>
              </Card>
            ))}
          </div>
        </div>
      </section>
    </main>
  )
}

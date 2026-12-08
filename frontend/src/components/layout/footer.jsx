import { Activity } from 'lucide-react'
import { Link } from 'react-router-dom'
import { SdgIconSticker } from '@/components/brand/sdg-sticker'
import { WaterDropLogo } from '@/components/brand/water-drop-logo'
import { Badge, Button } from '@/components/ui'

export function Footer() {
  return (
    <footer className="border-t border-carbon bg-paper-white text-carbon">
      <div className="mx-auto flex max-w-7xl flex-col gap-6 px-6 py-10 md:flex-row md:items-center md:justify-between">
        <div className="flex items-start gap-3.5">
          <WaterDropLogo size="md" />
          <div className="space-y-1">
            <div className="flex flex-wrap items-center gap-2">
              <span className="text-base font-extrabold">
                小水滴 WaterDrop AIoT 智慧飲水機
              </span>
              <Badge tone="mint" size="sm">
                NCU MIS IoT
              </Badge>
            </div>
            <p className="text-xs font-medium text-carbon/75">
              國立中央大學資訊管理學系・物聯網實務應用期末專案｜團隊成員：蔡瑞陽、陳俊岳、蔡仁懋
            </p>
          </div>
        </div>

        <div className="flex flex-wrap items-center gap-3">
          <SdgIconSticker goal="wheel" size="sm" tilt="right" />
          <Button as={Link} to="/status" variant="secondary" size="sm">
            <Activity className="size-3.5" aria-hidden="true" />
            API Health 狀態檢查
          </Button>
        </div>
      </div>
    </footer>
  )
}

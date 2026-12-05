import type { ReactNode, SVGProps } from 'react'
import type { IconName } from '../data/features'

const iconPaths: Record<IconName, ReactNode> = {
  workflow: <><rect x="3.5" y="3.5" width="6" height="6" rx="1.5" /><rect x="14.5" y="14.5" width="6" height="6" rx="1.5" /><path d="M9.5 6.5h3a2 2 0 0 1 2 2v6" /><path d="M12 17.5h2.5" /></>,
  memory: <><path d="M12 3.5 19 6v5.5c0 4.4-2.9 7.3-7 9-4.1-1.7-7-4.6-7-9V6l7-2.5Z" /><path d="m9 12 2 2 4-4" /></>,
  shield: <><path d="M12 3.5 19 6v5.5c0 4.4-2.9 7.3-7 9-4.1-1.7-7-4.6-7-9V6l7-2.5Z" /><path d="M12 8v4l2.5 1.5" /></>,
  pulse: <><path d="M3 12h4l2.2-6 4.1 12 2.2-6H21" /></>,
  arrow: <><path d="M5 12h14" /><path d="m13 6 6 6-6 6" /></>,
  check: <path d="m5 12 4 4L19 6" />,
  spark: <><path d="m12 3 1.7 5.3L19 10l-5.3 1.7L12 17l-1.7-5.3L5 10l5.3-1.7L12 3Z" /><path d="m19 16 .8 2.2L22 19l-2.2.8L19 22l-.8-2.2L16 19l2.2-.8L19 16Z" /></>,
  menu: <><path d="M4 7h16M4 12h16M4 17h16" /></>,
  close: <><path d="m6 6 12 12M18 6 6 18" /></>,
  play: <><path d="m8 5 11 7-11 7V5Z" /></>,
  bolt: <path d="m13 2-3 9h7L9 22l3-9H5l8-11Z" />,
  refresh: <><path d="M20 7v5h-5" /><path d="M4.7 9A7.5 7.5 0 0 1 18 6l2 6" /><path d="M4 17v-5h5" /><path d="M19.3 15A7.5 7.5 0 0 1 6 18l-2-6" /></>,
  layers: <><path d="m12 3 9 5-9 5-9-5 9-5Z" /><path d="m3 12 9 5 9-5" /><path d="m3 16 9 5 9-5" /></>,
  clock: <><circle cx="12" cy="12" r="8.5" /><path d="M12 7v5l3 2" /></>,
  terminal: <><path d="m5 7 4 4-4 4" /><path d="M12 16h7" /><rect x="2.5" y="3.5" width="19" height="17" rx="2.5" /></>,
  activity: <><path d="M3 12h4l2-7 4 14 2-7h6" /></>,
}

type IconProps = SVGProps<SVGSVGElement> & {
  name: IconName
  size?: number
}

export function Icon({ name, size = 20, ...props }: IconProps) {
  return (
    <svg
      aria-hidden="true"
      width={size}
      height={size}
      viewBox="0 0 24 24"
      fill="none"
      stroke="currentColor"
      strokeWidth={1.7}
      strokeLinecap="round"
      strokeLinejoin="round"
      {...props}
    >
      {iconPaths[name]}
    </svg>
  )
}

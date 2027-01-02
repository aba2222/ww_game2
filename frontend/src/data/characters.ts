export interface CharacterStyle {
  id: string
  name: string
  title: string
  portraitUrl: string | null
  hair: string
  hairShade: string
  eyes: string
  outfit: string
  accent: string
  hairStyle: 'long' | 'bob' | 'short' | 'twintail' | 'side' | 'layered'
  accessory: 'ribbon' | 'glasses' | 'clip' | 'collar' | 'scarf' | 'none'
}

// Neutral cross-game anime character roster — strictly NEVER tied to Werewolf/Good faction!
export const CHARACTER_STYLES: Record<string, CharacterStyle> = {
  rin: { id: 'rin', name: '爱莉希雅', title: '崩坏3 · 无瑕之人', portraitUrl: '/portraits/rin.jpg', hair: '#f2c7dc', hairShade: '#c78eae', eyes: '#9f7ee8', outfit: '#f4eef6', accent: '#f0b6d0', hairStyle: 'long', accessory: 'clip' },
  sumi: { id: 'sumi', name: '流萤', title: '星穹铁道 · 格拉默铁骑', portraitUrl: '/portraits/sumi.jpg', hair: '#d2dde2', hairShade: '#88b3b0', eyes: '#62b6d6', outfit: '#2a383c', accent: '#6be0b8', hairStyle: 'long', accessory: 'ribbon' },
  ao: { id: 'ao', name: '芙宁娜', title: '原神 · 众水女王', portraitUrl: '/portraits/ao.jpg', hair: '#e4ecf7', hairShade: '#5d95d8', eyes: '#3f76c7', outfit: '#1c2b56', accent: '#72d5ff', hairStyle: 'bob', accessory: 'collar' },
  yuzu: { id: 'yuzu', name: '今汐', title: '鸣潮 · 今州令尹', portraitUrl: '/portraits/yuzu.jpg', hair: '#eef2f5', hairShade: '#b8c4cd', eyes: '#e6b85a', outfit: '#233238', accent: '#e8c77b', hairStyle: 'long', accessory: 'clip' },
  ritsu: { id: 'ritsu', name: '卡芙卡', title: '星穹铁道 · 星核猎手', portraitUrl: '/portraits/ritsu.jpg', hair: '#8d2f52', hairShade: '#581a33', eyes: '#9d6fb0', outfit: '#211926', accent: '#e8c77b', hairStyle: 'layered', accessory: 'collar' },
  shio: { id: 'shio', name: '阿米娅', title: '明日方舟 · 罗德岛领袖', portraitUrl: '/portraits/shio.jpg', hair: '#6b4d3e', hairShade: '#422d23', eyes: '#4aa89c', outfit: '#283c4c', accent: '#62cde0', hairStyle: 'bob', accessory: 'scarf' },
  saku: { id: 'saku', name: '星见雅', title: '绝区零 · 对空六课课长', portraitUrl: '/portraits/saku.jpg', hair: '#252935', hairShade: '#13161f', eyes: '#cf4c5a', outfit: '#1f2d38', accent: '#e8c77b', hairStyle: 'long', accessory: 'collar' },
  suzu: { id: 'suzu', name: '砂狼白子', title: '蔚蓝档案 · 阿拜多斯对策委', portraitUrl: '/portraits/suzu.jpg', hair: '#cfd6e0', hairShade: '#909bad', eyes: '#6dc4e8', outfit: '#222c42', accent: '#66d0f5', hairStyle: 'bob', accessory: 'scarf' },
  haru: { id: 'haru', name: '守岸人', title: '鸣潮 · 黑海岸守望者', portraitUrl: '/portraits/haru.jpg', hair: '#cadbf0', hairShade: '#8aaad2', eyes: '#6ed4d4', outfit: '#23304d', accent: '#72d5ff', hairStyle: 'long', accessory: 'clip' },
  aoi: { id: 'aoi', name: '黄泉', title: '星穹铁道 · 巡海游侠', portraitUrl: '/portraits/aoi.jpg', hair: '#6d508d', hairShade: '#412b5a', eyes: '#b85378', outfit: '#221c30', accent: '#d8667c', hairStyle: 'long', accessory: 'scarf' },
  toru: { id: 'toru', name: '维尔汀', title: '重返未来：1999 · 司辰', portraitUrl: '/portraits/toru.jpg', hair: '#c5cbd4', hairShade: '#87919e', eyes: '#78968f', outfit: '#23242b', accent: '#c95c66', hairStyle: 'short', accessory: 'collar' },
  mashiro: { id: 'mashiro', name: '雷电将军', title: '原神 · 稻妻鸣神', portraitUrl: '/portraits/mashiro.jpg', hair: '#4f3a82', hairShade: '#2e1f54', eyes: '#9d72e0', outfit: '#2b1e44', accent: '#e8c77b', hairStyle: 'long', accessory: 'clip' },
}

export function getCharacterStyle(id?: string): CharacterStyle {
  return (id && CHARACTER_STYLES[id]) || CHARACTER_STYLES.rin
}

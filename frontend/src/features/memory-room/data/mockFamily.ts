export type InteractableId =
  | 'interact_photo_frame'
  | 'interact_radio'
  | 'interact_tea'
  | 'interact_calendar'
  | 'interact_companion'
  | 'interact_memory_box'
  | 'interact_pillbox'

export type PhotoTheme = 'classic' | 'spring_trip'

export type WeatherMode = 'clear' | 'rain' | 'petals'

export type CameraViewId = 'overview' | 'tea_corner' | 'memory_wall' | 'courtyard'

export interface KeepsakeItem {
  id: string
  name: string
  era: string
  emoji: string
  story: string
  question: string
  warmAnswer: string
}

export const MEMORY_KEEPSAKES: KeepsakeItem[] = [
  {
    id: 'watch',
    name: '老式上海牌机械表',
    era: '1978 年 · 结婚纪念',
    emoji: '⌚',
    story: '这是当年发了三个月工资买下的上海牌手表，每天晚上睡前都要给它轻轻上弦，滴答滴答陪着一家人走过了四十多个春秋。',
    question: '您还记得每天晚上给它上弦的声音吗？',
    warmAnswer: '咔哒咔哒的清脆声，一听见就觉得日子踏实又安稳。',
  },
  {
    id: 'fan',
    name: '苏州檀香折扇',
    era: '1986 年 · 夏夜纳凉',
    emoji: '🪭',
    story: '那年夏天在院子里乘凉，您摇着这把散发着淡淡檀香味的折扇，给刚学会背诗的小雅和小明讲牛郎织女的故事。',
    question: '摇一摇这把扇子，最先想到夏天的什么味道？',
    warmAnswer: '井水冰过的西瓜甜味，还有院子里盛开的晚香玉和花露水香！',
  },
  {
    id: 'ticket',
    name: '大戏院戏曲旧票根',
    era: '1992 年 · 周末看戏',
    emoji: '🎭',
    story: '您最爱听经典折子戏，每次去戏院前都要泡上一壶浓茶装在保温杯里，散场回家的路上还会轻轻哼上两句。',
    question: '今天要不要也让留声机为您放一段熟悉的调子？',
    warmAnswer: '好呀，听听老调子，心里最舒坦！',
  },
  {
    id: 'award',
    name: '先进工作者红皮奖状',
    era: '1998 年 · 光荣岁月',
    emoji: '🏅',
    story: '在岗位上兢兢业业工作了三十多年，这张烫金红皮奖状一直小心夹在书架里，孩子们每次回家都要拿出来夸您了不起。',
    question: '看到这张奖状，是不是特别有成就感？',
    warmAnswer: '一辈子的踏实付出，全家人都为您感到骄傲！',
  },
]

export interface InteractableMeta {
  id: InteractableId
  label: string
  hint: string
  badgeColor: string
}

export interface FamilyMember {
  id: 'daughter' | 'son' | 'granddaughter' | 'grandson'
  name: string
  relation: string
  displayLabel: string
  avatarBg: string
  shirtColor: string
  hairColor: string
  accentColor: string
  featureText: string
  gentleHint: string
  greeting: string
  newMessageGreeting: string
  favoriteItem: string
  favoriteIcon: string
  favoriteHint: string
  replyAck: string
  /** Normalized position [x, y] inside the 640x440 family photo canvas */
  photoAnchor: { x: number; y: number; r: number }
}

export interface PreferenceQuestion {
  id: string
  itemTitle: string
  itemIcon: string
  itemDesc: string
  targetMemberId: FamilyMember['id']
  gentleHint: string
  praiseText: string
}

export interface CalendarReminder {
  id: string
  time: string
  title: string
  from: string
  isNew?: boolean
}

export const INTERACTABLE_METAS: Record<InteractableId, InteractableMeta> = {
  interact_photo_frame: {
    id: 'interact_photo_frame',
    label: '看全家福',
    hint: '认认照片里的家人',
    badgeColor: '#D9822B',
  },
  interact_radio: {
    id: 'interact_radio',
    label: '听家人说话',
    hint: '听声音猜猜是谁',
    badgeColor: '#C85A32',
  },
  interact_tea: {
    id: 'interact_tea',
    label: '这道菜留给谁',
    hint: '猜猜家人的最爱',
    badgeColor: '#4F7A5A',
  },
  interact_calendar: {
    id: 'interact_calendar',
    label: '看今日日历',
    hint: '今天的温馨安排',
    badgeColor: '#B84336',
  },
  interact_companion: {
    id: 'interact_companion',
    label: '跟小栖聊聊',
    hint: '暖心陪伴小助手',
    badgeColor: '#7A6855',
  },
  interact_memory_box: {
    id: 'interact_memory_box',
    label: '记忆百宝箱',
    hint: '打开怀旧老物件重温往事',
    badgeColor: '#9E5A38',
  },
  interact_pillbox: {
    id: 'interact_pillbox',
    label: '智能提醒药盒',
    hint: '查看今日服药与喝水打卡',
    badgeColor: '#2E7D60',
  },
}

export const FAMILY_MEMBERS: FamilyMember[] = [
  {
    id: 'daughter',
    name: '林小雅',
    relation: '女儿',
    displayLabel: '女儿 · 小雅',
    avatarBg: '#FDE9D9',
    shirtColor: '#E59866',
    hairColor: '#3B2820',
    accentColor: '#D97736',
    featureText: '戴着圆眼镜，穿着暖杏色毛衣',
    gentleHint: '提示：戴圆眼镜、笑起来很温柔，每个周末都来陪您喝绿茶的，是女儿小雅呀。',
    greeting: '妈，我是小雅呀！今天太阳挺暖和的，您记得下午泡杯热茶，我周六带您爱吃的桂花糕来看您！',
    newMessageGreeting: '妈，刚发了张咱们春游的新合照到相框里啦！您快点开看看，花开得可好看了，这周日我带乐乐一起回家吃午饭！',
    favoriteItem: '明前龙井绿茶',
    favoriteIcon: '🍵',
    favoriteHint: '提示：每次回来看您，最喜欢和您在阳台泡一壶清香绿茶的，是女儿小雅。',
    replyAck: '已帮您把悄悄话发给女儿小雅啦，她看到一定会特别开心！',
    photoAnchor: { x: 205, y: 215, r: 74 },
  },
  {
    id: 'son',
    name: '林建国',
    relation: '儿子',
    displayLabel: '儿子 · 建国',
    avatarBg: '#E1EEF8',
    shirtColor: '#4A6FA5',
    hairColor: '#2A2522',
    accentColor: '#3D5F91',
    featureText: '利落短发，穿着藏蓝色衬衫',
    gentleHint: '提示：穿藏蓝衬衫、个子高高，从小最爱吃您做的红烧肉的，是儿子建国呀。',
    greeting: '妈，我是建国！天冷了记得多穿件背心，这周日我回家给您修修阳台那把摇椅，顺便蹭一顿您的红烧肉！',
    newMessageGreeting: '妈，我是建国，刚在手机上给您定了周日上午十点的家庭聚餐提醒，到点我开车来接您！',
    favoriteItem: '拿手红烧肉',
    favoriteIcon: '🥘',
    favoriteHint: '提示：每次回家都馋您做的红烧肉，连汤汁都要拌两碗饭的，是儿子建国。',
    replyAck: '已把您的语音留言发给儿子建国啦，他忙完就会听！',
    photoAnchor: { x: 435, y: 205, r: 76 },
  },
  {
    id: 'granddaughter',
    name: '乐乐',
    relation: '外孙女',
    displayLabel: '外孙女 · 乐乐',
    avatarBg: '#FFF4D6',
    shirtColor: '#F2B84B',
    hairColor: '#3D2B1F',
    accentColor: '#D69524',
    featureText: '扎着可爱双马尾，穿鹅黄色衣服',
    gentleHint: '提示：扎着两个小辫子、爱画画也爱吃甜点的小姑娘，是外孙女乐乐呀。',
    greeting: '外婆外婆！我是乐乐！我昨天画了一张咱俩在公园放风筝的画，老师还给我贴了小红花，下次带给您看！',
    newMessageGreeting: '外婆！妈妈把咱们春游拍的照片传到客厅相框里啦，我在照片里比了剪刀手，您快找找我！',
    favoriteItem: '草莓奶油蛋糕',
    favoriteIcon: '🍰',
    favoriteHint: '提示：扎着双马尾、每次来都眼巴巴盼着吃甜甜小蛋糕的，是外孙女乐乐。',
    replyAck: '已把您的话转达给外孙女乐乐啦，小丫头准高兴得跳起来！',
    photoAnchor: { x: 112, y: 278, r: 62 },
  },
  {
    id: 'grandson',
    name: '阳阳',
    relation: '孙子',
    displayLabel: '孙子 · 阳阳',
    avatarBg: '#E3F4EC',
    shirtColor: '#5B9A8B',
    hairColor: '#2E2621',
    accentColor: '#3F7D6E',
    featureText: '戴着小鸭舌帽，穿青绿色毛衣',
    gentleHint: '提示：戴着小帽子、精力满满，爱打羽毛球的小伙子，是孙子阳阳呀。',
    greeting: '奶奶好，我是阳阳！我刚学会了新的羽毛球发球动作，周末回去陪您下象棋，咱们再比一局！',
    newMessageGreeting: '奶奶，我是阳阳！周日我也跟姑姑一起回来，给您带新买的甜橘子！',
    favoriteItem: '羽毛球拍',
    favoriteIcon: '🏸',
    favoriteHint: '提示：戴着小帽子、一到周末就约同学去球馆打羽毛球的，是孙子阳阳。',
    replyAck: '已把您的留言发给孙子阳阳啦，他周末一定准时来陪您下棋！',
    photoAnchor: { x: 530, y: 278, r: 62 },
  },
]

export const PREFERENCE_QUESTIONS: PreferenceQuestion[] = [
  {
    id: 'pref_pork',
    itemTitle: '红烧肉',
    itemIcon: '🥘',
    itemDesc: '色泽红亮、软糯香甜，每次回来都要盛两大碗饭配着吃。',
    targetMemberId: 'son',
    gentleHint: '提示：最馋您拿手红烧肉、穿藏蓝衬衫的，是儿子建国呀。',
    praiseText: '没错！儿子建国从小就最爱吃您做的红烧肉，念叨好几天了。',
  },
  {
    id: 'pref_tea',
    itemTitle: '明前龙井绿茶',
    itemIcon: '🍵',
    itemDesc: '清香回甘的热茶，总爱在午后陪您坐在客厅边喝边聊家常。',
    targetMemberId: 'daughter',
    gentleHint: '提示：戴圆眼镜、最爱陪您慢悠悠喝绿茶的，是女儿小雅呀。',
    praiseText: '答对啦！女儿小雅最爱和您一起品热茶、聊家常。',
  },
  {
    id: 'pref_badminton',
    itemTitle: '羽毛球',
    itemIcon: '🏸',
    itemDesc: '活力满满的运动，总爱戴着小帽子去球馆挥拍，还爱陪您下象棋。',
    targetMemberId: 'grandson',
    gentleHint: '提示：戴着小帽子、精力充沛爱打羽毛球的，是孙子阳阳呀。',
    praiseText: '太棒了！孙子阳阳最喜欢打羽毛球，周末还要回来陪您下棋呢。',
  },
]

export const INITIAL_REMINDERS: CalendarReminder[] = [
  {
    id: 'rem_1',
    time: '下午 16:00',
    title: '喝一杯温水，活动一下肩膀',
    from: '小栖温馨提醒',
  },
  {
    id: 'rem_2',
    time: '晚上 19:30',
    title: '女儿小雅打视频电话聊家常',
    from: '女儿 · 小雅',
  },
]

export const NEW_FAMILY_REMINDER: CalendarReminder = {
  id: 'rem_new_family',
  time: '本周日 10:30',
  title: '小雅、建国带乐乐和阳阳回家吃团圆饭',
  from: '家属端刚发来',
  isNew: true,
}

export const COMPANION_LINES: string[] = [
  '下午四点的阳光真暖和呀，您今天精神怎么样？想看全家福还是听听家人的声音？',
  '不用着急，慢慢来就好。客厅里的相框、收音机、热茶和日历，点一下都能陪您玩一会儿。',
  '小雅和建国都很惦记您呢，刚才还说这周末要回来陪您吃饭、喝茶。',
]

export function getMemberById(id: FamilyMember['id']): FamilyMember {
  return FAMILY_MEMBERS.find((m) => m.id === id) ?? FAMILY_MEMBERS[0]
}

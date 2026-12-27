import atexit
import math
import os
import queue
import time
import signal
import sys
import numpy as np
import raylib_nb as rl
import threading
import subprocess
from contextlib import contextmanager
from collections.abc import Callable
from collections import deque
from enum import IntEnum, StrEnum
from pathlib import Path
from typing import TYPE_CHECKING, NamedTuple
from importlib.resources import as_file, files
from openpilot.common.swaglog import cloudlog
from openpilot.common.hardware import HARDWARE, PC
from openpilot.system.ui.lib.multilang import FONT_FALLBACK_LANGUAGES, TRANSLATIONS_DIR, multilang
from openpilot.common.realtime import Ratekeeper

from openpilot.system.ui.sunnypilot.lib.application import GuiApplicationExt
if TYPE_CHECKING:
  from openpilot.system.ui.widgets import Widget

_DEFAULT_FPS = int(os.getenv("FPS", {'tizi': 20}.get(HARDWARE.get_device_type(), 60)))
MOUSE_THREAD_RATE = 140  # touch controller runs at 140Hz
MAX_TOUCH_SLOTS = 2
TOUCH_HISTORY_TIMEOUT = 3.0  # Seconds before touch points fade out

BIG_UI = os.getenv("BIG", "0") == "1"
ENABLE_VSYNC = os.getenv("ENABLE_VSYNC", "0") == "1"
SHOW_FPS = os.getenv("SHOW_FPS") == "1"
SHOW_TOUCHES = os.getenv("SHOW_TOUCHES") == "1"
SCALE = float(os.getenv("SCALE", "1.0"))
GRID_SIZE = int(os.getenv("GRID", "0"))
PROFILE_RENDER = int(os.getenv("PROFILE_RENDER", "0"))
PROFILE_STATS = int(os.getenv("PROFILE_STATS", "100"))  # Number of functions to show in profile output
RECORD = os.getenv("RECORD") == "1"
RECORD_OUTPUT = str(Path(os.getenv("RECORD_OUTPUT", "output")).with_suffix(".mp4"))
RECORD_QUALITY = int(os.getenv("RECORD_QUALITY", "23"))  # Dynamic bitrate quality level (CRF); 0 is lossless (bigger size), max is 51, default is 23 for x264
RECORD_BITRATE = os.getenv("RECORD_BITRATE", "")  # Target bitrate e.g. "2000k" (overrides RECORD_QUALITY when set)
RECORD_SPEED = int(os.getenv("RECORD_SPEED", "1"))  # Speed multiplier
OFFSCREEN = os.getenv("OFFSCREEN") == "1"  # Disable FPS limiting for fast offline rendering

BURN_IN_MODE = "BURN_IN" in os.environ
# a pixel's burn-in risk by its blue, from green to yellow to red
def _burn_in_colors() -> np.ndarray:
  """each blue value's color: red rising from 0 to 0.5, then green falling from 0.5 to 1"""
  value = np.arange(256) / 255
  colors = np.zeros((256, 4))
  colors[:, 0] = np.clip(value * 2, 0, 1)
  colors[:, 1] = 1 - np.clip((value - 0.5) * 2, 0, 1)
  colors[:, 3] = 1
  return np.round(colors * 255).astype(np.uint8)


BURN_IN_COLORS = _burn_in_colors()


DEFAULT_TEXT_SIZE = 60
DEFAULT_TEXT_COLOR = rl.Color(255, 255, 255, int(255 * 0.9))

# Qt draws fonts accounting for ascent/descent differently, so compensate to match old styles
# The real scales for the fonts below range from 1.212 to 1.266
FONT_SCALE = 1.242 if BIG_UI else 1.16

ASSETS_DIR = files("openpilot.selfdrive").joinpath("assets")
FONT_DIR = ASSETS_DIR.joinpath("fonts")
EXTRA_FONT_CHARS = "–‑✓×°§•X⚙✕◀▶✔⌫⇧␣○●↳çêüñ–‑✓×°§•€£¥"
ZH_CHT_CHARS = "¡¢£¤¥¦§¨©ª«¬­®¯°±²³´µ¶·¸¹º»¼½¾¿ÀÁÂÃÄÅÆÇÈÉÊËÌÍÎÏÐÑÒÓÔÕÖ×ØÙÚÛÜÝÞßàáâãäåæçèéêëìíîïðñòóôõö÷øùúûüýþÿĀāĂăĐđĒēĚěĨĩĪīŃńŇňŌōŎŏŒœŨũŪūŬŭˇˉˊˋ˙ΑΒΓΔΕΖΗΘΙΚΛΜΝΞΟΠΡΣΤΥΦΧΨΩαβγδεζηθικλμνξοπρστυφχψωУакнрсьїทยไ‐‑‒–—―‖‘’‚“”„†‡•‥…‧‰′″‵‹›※‼€℃℅℉ⅠⅡⅢⅣⅤⅥⅦⅧⅨⅩ←↑→↓↖↗↘↙⇧√∞∟∠∣∥∩∪∫∮∴∵∽≠≡≦≧⊥⊿␣─│┌┐└┘├┤┬┴┼═╞╡╪╭╮╯╰╱╲╳╴▁▂▃▄▅▆▇█▉▊▋▌▍▎▏▔▕■□▲△▶▼▽◀◆◇○◎●◢◣◤◥★☆☉♀♁♂♥✓　、。〃々〈〉《》「」『』【】〒〔〕〝〞〡〢〣〤〥〦〧〨〩ぁあぃいぅうぇえぉおかがきぎくぐけげこごさざしじすずせぜそぞただちぢっつづてでとどなにぬねのはばぱひびぴふぶぷへべぺほぼぽまみむめもゃやゅゆょよらりるれろゎわゐゑをんゔゕゖ゙゚゛゜ゝゞゟ゠ァアィイゥウェエォオカガキギクグケゲコゴサザシジスズセゼソゾタダチヂッツヅテデトドナニヌネノハバパヒビピフブプヘベペホボポマミムメモャヤュユョヨラリルレロヮワヰヱヲンヴヵヶヷヸヹヺ・ーヽヾㄅㄆㄇㄈㄉㄊㄋㄌㄍㄎㄏㄐㄑㄒㄓㄔㄕㄖㄗㄘㄙㄚㄛㄜㄝㄞㄟㄠㄡㄢㄣㄤㄥㄦㄧㄨㄩ㊣㎎㎏㎜㎝㎞㎡㏄㏎㏑㏒㏕一丁七丈三上下不丐丑且丕世丘丙丞丟並丫中丰串丸丹主乃久么之乍乎乏乒乓乖乘乙九乞也乩乳乾亀亂了予事二于云互五井亙些亞亟亡亢交亥亦亨享京亭亮亳人什仁仃仄仆仇今介仍仔仕他仗付仙仝仞仟代令以仰仲仳件任份仿企伉伊伋伍伏伐休伕伙伯估伴伶伸伺似伽佃但佇佈位低住佐佑体佔何佗余佚佛作佝佞你佣佩佬佯佰佳併佺佻佾使侃來侈例侍侏侑侖供依侮侯侵侶侷便係促俄俊俎俏俐俑俗俘俚保俞俟俠信修俯俱俳俸俺俾倀倆倉個倌倍倏們倒倔倖倘候倚借倡倣倥倦倨倩倪倫倭值偃假偉偌偎偏偕做停健偭偯側偵偶偷偺偽傀傅傍傑傖傘備傚傢催傭傯傲傳債傷傻傾僅僇僎像僑僕僖僚僥僧僩僭僮僯僱僵價僻儀儂億儅儈儉儐儒儔儕儘償儡優儲儳儷儸儻儼儿兀允元兄充兆兇先光克兌免兒兔兕兗兙兛兜兝兞兡兢兣入內全兩八公六兮共兵其具典兼冀冉冊再冑冒冕冗冠冢冤冥冪冬冰冶冷冽准凋凌凍凜凝几凡凰凱凳凶凸凹出函刀刁刃分切刈刊刎刑划刖列初刣判別刨利刪刮到制刷券刺刻剁剃則削剋剌前剎剔剖剛剜剝剩剪副割剴創剷剽剿劂劃劇劈劉劊劍劑劓力功加劣助努劫劬劻劾勁勃勇勉勒動勗勘務勛勝勞募勢勣勤勦勰勳勵勸勺勻勾勿包匆匈匍匏匐匕化北匙匝匠匡匣匪匯匱匹匾匿區十千卄卅升午卉半卑卒卓協南博卜卞占卡卦卮卯印危即卵卷卸卹卻卿厄厘厚厝原厥厦厨厭厲去參又叉及友双反叔取受叛叟叢口古句另叨叩只叫召叭叮可台叱史右叵司叻叼吁吃各吆合吉吊吋同名后吏吐向吒君吝吞吟吠否吧吩含听吭吮吱吳吵吶吸吹吻吼吾呀呂呃呆呈告呎呢周呱味呵呶呷呸呻呼命呾咀咄咆咋和咎咐咒咕咖咚咦咧咨咩咪咫咬咯咱咳咸咻咽咾咿哀品哂哄哆哇哈哉响哎哖員哥哦哨哩哪哭哮哲哺哼哽唁唆唇唉唏唐唔唧唪唬唭售唯唱唳唷唸唾啁啃啄商啊問啓啕啖啗啜啞啟啡啣啤啦啪啻啼啾喀喂喃善喆喇喉喊喋喔喘喙喚喜喝喟喧喪喫喬單喱喲喳喻嗅嗆嗇嗉嗎嗑嗓嗚嗜嗟嗡嗣嗤嗥嗦嗧嗨嗯嗶嗷嗹嗽嗾嘀嘆嘈嘉嘍嘎嘐嘓嘔嘕嘖嘗嘛嘟嘩嘮嘯嘰嘲嘴嘶嘹嘻嘿噍噎噓噗噙噢噤噥器噩噪噫噬噯噱噴噶噸噹嚀嚅嚇嚎嚏嚐嚕嚥嚨嚮嚴嚶嚷嚼囀囁囂囈囉囊囌囑囚四囝回因囤囪囫困固囿圃圄圈圉國圍園圓圖團土在圩圪圬圭圯地圳圻圾址坂均坊坍坎坏坐坑坔坟坡坤坦坩坪坭坵坷坼垂垃型垓垠垢垣垮垵垹埂埃埋城埒埔埕域埠埤埧執培基堀堂堃堅堆堉堊堝堠堡堤堪堯堰報場堵堺塊塋塌塑塒塔塗塘塚塞塢塩填塭塵塹塽塾墀境墅墊墓墘墜增墟墦墨墩墮墳墻墾壁壅壇壎壑壓壕壘壙壞壟壠壢壤壩士壬壯壳壹壺壽夏夔夕外夙多夜夠夢夣夤夥大天太夫夭央失夷夸夾奄奇奈奉奎奏奐契奔奕套奘奚奠奢奧奩奪奭奮女奴奶奸她好妁如妃妄妊妍妒妓妖妙妝妞妣妤妥妨妮妯妳妹妻妾姅姆姊始姍姐姑姒姓委姘姚姜姣姥姦姨姪姬姵姻姿威娃娉娌娑娓娘娛娜娟娠娣娥娩娶娼婀婁婆婉婊婚婢婦婪婷婿媒媗媚媛媧媲媳媼媽媾嫁嫂嫉嫌嫖嫗嫘嫡嫣嫦嫩嫵嫻嬈嬉嬋嬌嬝嬤嬪嬰嬴嬸孀孃子孑孓孔孕字存孚孛孜孝孟季孤孩孫孰孱孳孵學孺孽孿它宅宇守安宋完宏宗官宙定宛宜客宣室宥宦宮宰害宴宵家宸容宿寂寄寅密寇富寐寒寓寗寞察寡寢寤寥實寧寨審寫寬寮寰寵寶寸寺封射將專尉尊尋對導小少尖尚尢尤尫尬就尷尸尹尺尼尾尿局屁居屆屈屋屍屎屏屐屑展屘屜屝屠屢層履屨屬屯山屹岌岐岑岔岡岩岫岱岳岷岸岺峎峒峙峨峪峭峯峰峴島峻峽崀崁崆崇崎崑崔崖崗崙崚崛崠崢崤崧崩崴嵇嵌嵐嵙嵩嵯嵵嶄嶇嶐嶔嶝嶸嶺嶼嶽巃巉巍巒巔巖川州巡巢工左巧巨巫差己已巳巴巷巽巾市布帆希帑帕帖帘帚帛帝帟帥師席帳帶帷常帽幀幃幅幌幔幕幗幛幟幡幢幣幫干平年并幸幹幻幼幽幾庄庇床序底庖店庙庚府庠度座庫庭庵庶康庸庾廁廂廄廈廉廊廍廓廖廚廝廟廠廢廣廩廬廳延廷建廾廿弁弄弈弊弋式弒弓弔引弗弘弛弟弦弧弩弭弱張強弼彆彈彊彌彎彗彙彝形彣彤彥彩彪彫彬彭彰影彷役彼彿往征待徇很徉徊律後徐徑徒得徘徙徜從徠御徨復循徬微徵德徹徽心必忌忍忖志忘忙忝忠忪快忱念忸忽忿怎怏怒怔怕怖怛思怠怡急性怨怩怪怫怯怵恃恆恍恐恒恕恙恢恣恤恥恨恩恪恫恬恭息恰恿悄悅悉悌悍悔悖悚悟悠患您悲悴悵悶悸悻悼悽情惆惇惋惑惕惘惚惜惟惠惡惦惰惱想惴惶惹惺惻愀愁愆愈愉愍愎意愒愕愚愛愜感愣愧愴愷愾愿慄慇慈態慌慍慎慕慘慚慝慟慢慣慧慨慫慮慰慵慶慷慼慾憂憊憎憐憑憔憚憤憧憩憫憬憮憲憶憾懂懇懈應懊懋懍懣懦懲懵懶懷懸懺懼懾懿戀戈戊戌戍戎成我戒戕或戚戛戟戡戢截戮戰戲戳戴戶戾房所扁扇扈扉手才扎扑扒打扔托扛扣扭扮扯扳扶批扼找承技抄抆抉把抑抒抓投抖抗折抨披抬抱抵抹押抽抿拂拄拆拇拈拉拋拌拍拎拐拒拓拔拕拖拗拘拙拚招拜括拭拮拯拱拳拴拷拼拽拾拿持挂指挈按挑挖挨挪挫振挹挺挽挾捂捆捉捌捍捎捏捐捕捧捨捩捫捱捲捶捷捺捻掀掃掄授掉掌掏排掖掘掙掛掠採探掣接控推掩措掬揀揆揉揍描提插揖揚換握揣揩揪揭揮援揹搆損搏搓搔搖搗搜搞搪搬搭搴搶搽搾摑摒摔摘摟摧摩摭摯摸摹摺摻撇撈撐撒撓撕撙撚撞撢撤撥撩撫撬播撮撰撲撳撻撼撾撿擁擂擄擅擇擊擋操擎擒擔擘據擠擢擦擬擭擰擱擲擴擷擺擻擾攀攆攏攔攘攙攜攝攣攤攪攫攬支收攸改攻放政故效敉敏救敔敕敖敗敘教敝敞敢散敦敬敲整敵敷數斂斃文斌斐斑斕斗料斛斜斟斡斤斥斧斫斬斯新斷方於施旁旅旋旌旎族旖旗既日旦旨早旬旭旱旺旻旼昀昂昆昇昊昌明昏易昔昕星映昤春昧昨昭是昱晁時晃晅晉晌晏晒晚晝晞晤晦晨普景晰晴晶晷智晾暄暇暈暉暍暐暑暖暗暘暝暢暨暫暮暱暴暸暹曄曆曇曉曖曙曜曝曠曦曩曬曰曲曳更曷書曹曼曾替最會月有朋服朔朕朗望朝期朦朧木未末本札朮朱朴朵朽杆杉李杏材村杓杖杗杙杜杞束杠杪杭杯杰東杲杳杵杷杼松板枇枉枋析枓枕林枚果枝枯枰枴架枸柄柏某柑柒染柔柙柚柝柞柢查柩柬柯柱柳柴柵柿栓栗栘校栩株栳核根格栽桀桁桂桃桄桅框案桌桐桑桓桔桶桿梀梁梂梃梅梆梓梔梗梘條梟梡梢梧梨梭梯械梱梳梵梹棄棉棋棍棒棕棗棘棚棟棠棣棧森棲棵棹棺棻椅植椎椒椗椰椿楂楊楒楓楔楚楛楝楞楠楣楨楫業楮極楷楹概榆榔榕榛榜榣榦榨榫榭榮榴榷榻槁槃構槌槍槐槓槨槭槳槺槽樁樂樅樊樑樓標樞樟模樣樵樸樹樺樽橄橇橈橋橘橙機橡橢橫橾檀檄檐檔檗檜檠檢檣檨檬檮檯檳檸檻櫂櫃櫓櫚櫛櫝櫟櫥櫬櫺櫻欄權欍欐欖欠次欣欲欺欽款歇歉歌歎歐歙歜歟歡止正此步武歧歪歲歷歸歹死歿殃殆殉殊殖殘殤殮殯殲段殷殺殼殿毀毅毆毋母每毒毓比毗毚毛毫毬毯毽氅氈氏氐民氓氖氛氟氣氤氦氧氨氫氬氮氯氳水永氾汀汁求汍汎汐汕汗汙汛汝汞江池污汨汪汫汰汲汴汶決汽汾沁沂沃沄沅沆沈沉沌沍沐沒沓沔沖沘沙沛沫沬沮沱河沸油治沼沽沾沿況泄泅泉泊泌泓泔法泖泗泛泜泠泡波泣泥注泮泯泰泱泳泵洋洌洎洒洗洘洛洞津洧洩洪洫洮洱洲洵洶洸洹活洽派流浘浙浚浥浦浩浪浬浮浯浴海浸浹涅涇消涉涊涌涎涓涔涕涪涮涯液涵涸涼涿淄淅淆淇淋淌淑淒淘淙淚淞淡淤淦淨淪淫淬淮深淳淵混淸淹淺添淼清渙渚減渝渠渡渣渤渥渦測渭港渲渴游渺渾湃湄湊湍湎湔湖湘湛湟湣湧湩湮湯湲湳湶溉源準溘溜溝溟溢溥溧溪溫溯溴溶溺溼滂滄滅滇滋滌滑滓滔滕滬滯滲滴滷滾滿漁漂漆漏漓演漕漠漢漣漧漩漪漫漬漯漱漲漳漸漾漿潑潔潘潛潟潠潤潦潭潮潯潰潸潺潼澀澄澆澈澎澗澠澡澢澤澦澧澱澳澴澶澹激濁濂濃濆濓濕濘濛濟濠濡濤濩濫濬濮濯濰濱濺濾瀆瀉瀋瀏瀑瀕瀘瀚瀛瀝瀟瀧瀨瀰瀲瀾灌灑灘灞灣灤灧火灰灶灸灼災炊炎炒炕炙炤炫炬炭炮炯炳炸為烈烊烏烘烙烜烤烯烹烽焉焊焙焚焜無焦焰然焿煆煉煌煎煒煖煙煜煞煤煥煦照煨煩煬煮煲煽熄熊熒熔熙熟熨熬熱熹熾燁燃燄燈燉燎燐燒燕燙燜營燠燥燦燧燬燭燮燴燸燻燼燾爆爍爐爛爨爪爬爭爰爵父爸爹爺爻爽爾牆片版牌牒牖牘牙牛牝牟牠牡牢牧物牯牲牴特牽犀犁犂犄犇犒犖犛犢犧犬犯狀狂狄狎狐狗狙狠狡狩狷狸狹狼狽猓猖猙猛猜猥猩猪猫猴猶猷猾猿獄獅獇獎獐獗獨獰獲獵獷獸獺獻玀玄玆率玉王玖玟玥玨玩玫玲玳玷玻珀珈珊珍珞珠珩珪班珮現琁球琅理琉琊琍琛琢琥琦琨琪琯琳琴琵琶琺琿瑀瑁瑄瑋瑕瑙瑚瑛瑜瑞瑟瑣瑤瑩瑪瑭瑯瑰瑾璀璃璇璉璋璘璜璞璟璣璦璧璨璩環璽璿瓅瓊瓏瓔瓖瓚瓜瓠瓢瓣瓤瓦瓩瓶瓷甄甌甍甕甘甚甜生甡產甥甦用甩甪甫甬甭甯田由甲申男甸甽畋界畎畏畑畔留畚畜畝畢略畦番畫畬異當畸畿疆疇疊疋疏疑疙疚疝疢疣疤疥疫疲疳疵疸疹疼疽疾痂病症痊痍痔痕痘痙痛痞痠痢痣痰痱痲痳痴痺痿瘀瘁瘉瘋瘍瘓瘟瘠瘡瘢瘤瘦瘧瘩瘴瘸瘺療癆癌癒癖癘癟癡癢癥癩癬癮癱癲癸登發白百皂的皆皇皈皋皎皓皖皚皮皰皴皺皿盂盃盅盆盈益盍盎盒盔盛盜盞盟盡監盤盥盧盪目盯盲直相盹盼盾省眇眉看真眠眨眩眶眷眸眺眼眾睏睛睜睞睡睢督睥睦睨睪睫睬睹睽睿瞄瞇瞋瞌瞎瞑瞞瞟瞠瞥瞧瞪瞬瞭瞰瞳瞻瞼瞽瞿矇矓矗矚矛矜矢矣知矩短矮矯石矺矽砂砌砍研砛砝砟砠砥砧砭砰砲破砷砸硃硎硐硘硝硤硦硫硬硯硼硿碇碉碌碎碑碓碗碘碟碣碧碩碰碳確碼碾磁磅磊磋磐磕磘磚磜磧磨磬磯磴磷磺礁礎礐礙礦礪礫礬示社祀祁祆祇祈祉祐祕祖祗祚祝神祟祠祥票祭祺祿禁禍禎福禕禦禧禪禮禱禳禹禺禽禾禿秀私秈秉秋科秒秘租秣秤秦秧秩移稀稅稈程稍稔稚稜稞稟稠種稱稷稻稼稽稿穀穆穋穌積穎穗穠穡穢穩穫穴究穹空穿突窄窈窒窕窖窗窘窟窠窩窪窮窯窰窺窿竂竄竅竇竊立站竟章竣童竪竭端競竹竺竽竿笆笋笑笙笛笞笠符笨第笮笳筆等筋筍筏筐筑筒答策筠筧筮筵筷简箄箇箋箏箔箕算箝箠管箭箱箴箸節篁範篆篇築篌篏篙篛篠篡篤篦篩篷篾簇簌簍簑簞簡簣簧簪簫簷簸簽簾簿籀籃籌籍籐籟籠籣籤籥籬籮籲米籽粉粑粒粕粗粘粟粥粱粳粵粹粽精粿糊糎糕糖糙糜糝糞糟糠糢糧糯糰糸系糾紀紂約紅紆紇紉紊紋納紐純紕紗紙級紛紜素紡索紫紮累細紱紲紳紹紼絀終絃組絆結絕絛絞絡絢給絨絮絰統絲絳絹綁綉綏綑經綜綞綠綢綬維綰綱網綴綵綸綺綻綽綾綿緇緊緒緘緙線緝緞締緣編緩緬緯緲練緹緻縈縉縊縐縑縛縝縞縣縫縮縯縱縲縴縵縷縹總績縿繁繃繅繆繈繒織繕繙繚繞繡繩繪繫繭繳繹繼繽纂續纏纓纔纖纘纜缶缸缺缽罄罈罌罐罔罕罟罩罪置罰署罵罷罹羅羈羊羋羌美羔羗羚羞群羨義羯羲羶羸羹羼羽羿翁翅翊翌翎習翔翕翟翠翡翩翬翮翰翱翳翹翻翼耀老考耄者耆耋而耍耐耑耒耕耗耘耙耜耦耨耳耶耽耿聆聊聒聖聘聚聞聯聰聱聲聳聶職聽聾聿肄肅肆肇肉肋肌肓肖肘肚肛肝股肢肥肩肪肫肯肱育肴肺胃胄胆背胎胖胚胛胝胞胡胤胥胭胯胰胱胳胴胸胼能脂脅脆脈脊脖脚脣脤脩脫脯脰脹脾腆腋腌腎腐腑腓腔腕腥腦腫腮腰腱腳腴腸腹腺腿膀膂膈膊膏膘膚膛膜膝膠膨膩膳膺膽膾膿臀臂臃臆臉臍臏臘臚臟臢臣臥臧臨自臬臭至致臺臻臼臾舀舂舅與興舉舊舌舍舐舒舔舖舘舛舜舞舟舢舨航舫般舵舶舷船舺艇艋艘艙艦艮良艱色艷艾芉芋芍芎芒芙芝芟芣芥芬芭芯芰花芳芷芸芹芻芽芾苑苒苓苔苗苛苜苞苟苣若苦苧苯英苳茁茂范茄茅茆茉茗茨茫茭茱茲茴茵茶茸茹荀荃草荊荏荐荒荔荖荳荷荸荻荼莆莉莊莎莒莓莖莘莞莠莢莧莫莽莿菁菅菊菌菓菔菜菟菠菩華菰菱菲菴菸菽萃萄萇萊萋萌萍萎萡萣萬萱萵萸萼落葆葉著葛葡董葦葩葫葬葭葯葱葵葷蒂蒐蒙蒜蒞蒲蒸蒼蒿蓀蓁蓄蓆蓉蓊蓋蓑蓓蓬蓮蓿蔆蔑蔓蔔蔗蔚蔡蔣蔥蔦蔬蔭蔴蔽蕃蕈蕉蕊蕙蕞蕨蕩蕪蕭蕾薄薇薊薏薑薔薛薜薦薨薩薪薯薰薹薺藉藍藏藐藔藕藝藤藥藩藪藷藹藺藻蘆蘇蘊蘋蘑蘗蘚蘭蘸蘿虎虐虔處虛虜虞號虧虫虱虹虺虻蚊蚋蚌蚓蚜蚣蚤蚩蚪蚯蚱蚵蚶蛀蛄蛆蛇蛉蛋蛐蛔蛙蛛蛞蛟蛤蛭蛹蛻蛾蜀蜂蜃蜆蜇蜈蜊蜓蜘蜜蜞蜢蜥蜩蜴蜷蜻蜿蝌蝓蝕蝗蝙蝠蝦蝨蝴蝶蝸螂螃融螞螟螢螫螳螺螻蟀蟆蟈蟋蟑蟒蟠蟬蟯蟲蟳蟹蟻蟾蠅蠍蠔蠕蠟蠡蠢蠣蠱蠶蠹蠻血行衍術街衙衛衝衡衢衣表衫衰衷衹衽袁袂袈袋袍袒袖袞被袱裁裂裊裒裔裕裘裙補裝裟裡裨裯裳裴裸裹製褂複褊褐褒褓褕褚褡褥褪褫褲褶褸褻褽襄襖襞襟襠襤襪襬襯襲西要覃覆見規覓視覜覦親覬覲覺覽觀角觔解觴觸觼言訂訃計訊訌討訏訐訑訓訕訖託記訛訝訟訢訣訥訪設許訴訶診註証訾詁詆詐詔評詖詛詞詠詢詣試詨詩詫詬詭詮詰話該詳詹詻詼誅誇誌認誑誓誕誘誚語誠誡誣誤誥誦誧誨說誰課誶誹誼調諂諄談諉請諍諒論諛諜諦諧諫諭諮諱諳諶諷諸諺諼諾謀謁謂謄謊謎謐謗謙講謝謠謨謫謬謹譁譆證譎譏識譙譚譜譟警譫譬譯議譴護譽讀變讒讓讖讚讜谷谿豁豆豈豉豊豌豎豐豔豕豚象豢豪豫豬豭豳豹豺貂貉貊貌貍貓貝貞負財貢貧貨販貪貫責貯貲貳貴貶買貸費貼貽貿賀賁賂賃賄賅資賈賊賑賒賓賜賞賠賡賢賣賤賦質賬賭賴賸賺賻購賽贅贈贊贍贏贓贖贗贛赤赦赧赫赭走赳赴起趁超越趕趙趟趣趨足趴趺趾跆跋跌跎跑跚跛距跟跡跤跦跨跪路跳跺跼踏踐踝踞踟踡踢踩踫踱踴踵踹蹂蹄蹈蹉蹊蹋蹕蹙蹟蹣蹤蹦蹬蹲蹴蹶蹺蹼躁躂躅躇躉躊躋躍躑躓躡躪身躬躭躲躺躼軀車軋軌軍軏軒軔軛軟軸軻軼軾較載輊輋輒輓輔輕輛輜輝輞輟輥輦輩輪輯輳輸輻輾輿轂轄轅轉轍轎轔轟轡辛辜辟辣辦辨辭辮辯辰辱農迂迄迅迆迎近返迢迤迥迦迨迪迫迭述迴迷迸迺追退送逃逅逆逍透逐途逕逖逗這通逛逝逞速造逢連逮週進逵逶逸逼逾遁遂遇遊運遍過遏遐遑道達違遘遙遛遜遝遞遠遢遣遨適遭遮遲遴遵遶遷選遺遼遽避邀邁邂邃還邇邈邊邋邏邐邑邕邢那邦邨邪邱邵邶邸郁郃郊郎郝郡郢部郭郵都郾鄂鄉鄒鄗鄘鄙鄞鄧鄭鄰鄱鄴鄹酈酉酊酋酌配酒酗酣酥酩酪酬酴酵酷酸醃醇醉醋醒醜醞醣醫醬醮醱醴醺釀釁釅釆采釉釋里重野量釐金釗釘釙釜針釣釦釧釩釭釵鈀鈇鈉鈍鈎鈐鈑鈔鈕鈞鈣鈴鈷鈸鈹鈽鈾鈿鉀鉅鉉鉋鉍鉑鉗鉚鉛鉤鉸鉻鉼銀銃銅銑銓銖銘銜銨銬銲銳銷銻銼鋁鋅鋇鋉鋒鋤鋪鋰鋸鋼錄錏錐錕錘錙錚錠錡錢錦錨錫錮錯錳錶鍊鍋鍍鍔鍚鍛鍥鍬鍰鍵鍾鎂鎊鎌鎔鎖鎗鎘鎚鎢鎬鎮鎰鎳鏃鏈鏍鏑鏖鏗鏘鏜鏝鏞鏟鏡鏢鏤鏨鏽鐃鐘鐤鐫鐮鐲鐳鐵鐸鐺鑄鑑鑒鑛鑠鑣鑤鑪鑫鑰鑲鑷鑼鑽鑾鑿長門閂閃閉開閎閏閑閒間閔閘閡関閣閤閥閨閩閭閱閻闆闈闊闋闌闐闔闕闖關闡闢阜阡阪阬阮阱防阻阿陀陂附陋陌降限陘陛陜陝陞陡院陣除陪陬陰陲陳陴陵陶陷陸陽隄隅隆隊隋隍階隔隕隘隙際障隧隨險隱隴隸隹隻雀雁雄雅集雇雉雊雋雌雍雒雕雖雙雛雜雞離難雨雩雪雯雲零雷雹電需霄霆震霈霉霍霎霏霑霓霖霜霞霤霧霪霰露霸霹霽霾靂靄靈青靖靛靜非靠靡面靦靨革靴靶靼鞅鞋鞍鞏鞘鞠鞣鞦鞭韁韃韆韉韋韌韓韜韭音韶韹韻響頁頂頃項順須頊頌預頑頒頓頗領頜頡頤頫頭頰頷頸頹頻顆題額顎顏顓願顛類顥顧顫顯顰顱風颯颱颳颶颺颼飄飛食飢飧飩飪飭飯飲飴飼飽飾餃餅餉養餌餐餒餓餘餚餛餞餡館餮餵餽餾餿饅饉饑饒饕饗饜饞首香馥馨馬馭馮馱馳馴駁駐駑駒駕駙駛駝駟駢駭駱駿騁騎騖騙騫騰騵騷騾驀驃驅驍驕驗驚驛驟驢驥驪骨骯骰骷骸骼髁髏髑髒髓體髖高髡髦髭髮髯髻鬃鬆鬍鬚鬢鬣鬥鬧鬨鬮鬱鬲鬼魁魂魄魅魍魎魏魑魔魘魚魯魷鮑鮕鮘鮨鮪鮫鮭鮮鯀鯈鯉鯊鯓鯖鯛鯤鯧鯨鯽鰍鰓鰥鰭鰱鰲鰻鰾鱉鱔鱖鱗鱟鱷鱸鳥鳩鳯鳳鳴鳶鴃鴆鴉鴒鴕鴛鴣鴦鴨鴻鴿鵑鵝鵞鵠鵡鵪鵬鵲鶉鶯鶴鶸鶿鷂鷄鷓鷗鷥鷹鷺鸚鸛鸞鹵鹹鹼鹽鹿麂麋麒麓麗麝麟麥麩麴麵麻麼麾黃黌黍黎黏黑黔默黛黜黝點黠黨黯黴黷鼇鼎鼓鼕鼙鼠鼬鼯鼴鼻鼾齊齋齒齜齟齡齣齦齧齪齬齲齷龍龐龔龜국어한︰︱︳︴︵︶︷︸︹︺︻︼︽︾︿﹀﹁﹂﹃﹄﹉﹊﹋﹌﹍﹎﹏﹐﹒﹔﹕﹖﹗﹙﹚﹛﹜﹝﹞﹟﹠﹡﹢﹣﹤﹥﹦﹩﹪﹫！＃＄％＆（）＊＋，－．／０１２３４５６７８９：；＜＝＞？＠ＡＢＣＤＥＦＧＨＩＪＫＬＭＮＯＰＱＲＳＴＵＶＷＸＹＺ＼＿ａｂｃｄｅｆｇｈｉｊｋｌｍｎｏｐｑｒｓｔｕｖｗｘｙｚ｛｜｝､￣"
NOTO_FONTS = {
  "ja": "NotoSansCJKjp-Regular.otf",
  "ko": "NotoSansCJKkr-Regular.otf",
  "th": "NotoSansThai-Regular.ttf",
  "zh-CHS": "NotoSansCJKsc-Regular.otf",
  "zh-CHT": "NotoSansCJKtc-Regular.otf",
}


class FontWeight(StrEnum):
  NORMAL = "Inter-Regular.ttf" if BIG_UI else "Inter-Medium.ttf"
  MEDIUM = "Inter-Medium.ttf"
  BOLD = "Inter-Bold.ttf"
  SEMI_BOLD = "Inter-SemiBold.ttf"
  UNIFONT = "unifont.otf"
  AUDIOWIDE = "Audiowide-Regular.ttf"

  # Small UI fonts
  DISPLAY_REGULAR = "Inter-Regular.ttf"
  ROMAN = "Inter-Regular.ttf"
  DISPLAY = "Inter-Bold.ttf"


class TextAlignment(IntEnum):
  LEFT = 0
  CENTER = 1
  RIGHT = 2


class TextAlignmentVertical(IntEnum):
  TOP = 0
  MIDDLE = 1
  BOTTOM = 2


def font_fallback(font: rl.Font) -> rl.Font:
  """Use a Noto fallback for languages not covered by Inter."""
  if multilang.requires_font_fallback():
    return gui_app.fallback_font()
  return font


class MousePos(NamedTuple):
  x: float
  y: float


class MousePosWithTime(NamedTuple):
  x: float
  y: float
  t: float


class MouseEvent(NamedTuple):
  pos: MousePos
  slot: int
  left_pressed: bool
  left_released: bool
  left_down: bool
  t: float


class MouseState:
  def __init__(self, scale: float = 1.0):
    self._scale = scale
    self._events: deque[MouseEvent] = deque(maxlen=MOUSE_THREAD_RATE)  # bound event list
    self._prev_mouse_event: list[MouseEvent | None] = [None] * MAX_TOUCH_SLOTS

    self._rk = Ratekeeper(MOUSE_THREAD_RATE, print_delay_threshold=None)
    self._lock = threading.Lock()
    self._exit_event = threading.Event()
    self._thread = None

  def get_events(self) -> list[MouseEvent]:
    with self._lock:
      events = list(self._events)
      self._events.clear()
    return events

  def start(self):
    self._exit_event.clear()
    if self._thread is None or not self._thread.is_alive():
      self._thread = threading.Thread(target=self._run_thread, daemon=True)
      self._thread.start()

  def stop(self):
    self._exit_event.set()
    if self._thread is not None and self._thread.is_alive():
      self._thread.join()

  def _run_thread(self):
    while not self._exit_event.is_set():
      rl.poll_input_events()
      self._handle_mouse_event()
      self._rk.keep_time()

  def _handle_mouse_event(self):
    # TODO: read touch events from evdev directly to get real kernel timestamps.
    #  Polling at 140Hz with time.monotonic() causes timing jitter that makes scroll
    #  velocity oscillate (alternating high/low). Real timestamps would also let us
    #  detect swipe-stop-lift via event gaps instead of the fragile decel heuristic.
    for slot in range(MAX_TOUCH_SLOTS):
      mouse_pos = rl.get_touch_position(slot)
      x = mouse_pos.x / self._scale if self._scale != 1.0 else mouse_pos.x
      y = mouse_pos.y / self._scale if self._scale != 1.0 else mouse_pos.y
      ev = MouseEvent(
        MousePos(x, y),
        slot,
        rl.is_mouse_button_pressed(slot),  # noqa: TID251
        rl.is_mouse_button_released(slot),  # noqa: TID251
        rl.is_mouse_button_down(slot),
        time.monotonic(),
      )
      # Only add changes
      prev = self._prev_mouse_event[slot]
      if prev is None or ev[:-1] != prev[:-1]:
        with self._lock:
          self._events.append(ev)
        self._prev_mouse_event[slot] = ev


class GuiApplication(GuiApplicationExt):
  def __init__(self, width: int | None = None, height: int | None = None):
    self._set_log_callback()

    self._fonts: dict[FontWeight, rl.Font] = {}
    self._fallback_fonts: dict[str, rl.Font] = {}
    self._font_chars: set[str] = set()
    self._width = width if width is not None else GuiApplication._default_width()
    self._height = height if height is not None else GuiApplication._default_height()

    if PC and os.getenv("SCALE") is None:
      self._scale = self._calculate_auto_scale()
    else:
      self._scale = SCALE

    # Scale, then ensure dimensions are even
    self._scaled_width = int(self._width * self._scale)
    self._scaled_height = int(self._height * self._scale)
    self._scaled_width += self._scaled_width % 2
    self._scaled_height += self._scaled_height % 2

    self._ffmpeg_proc: subprocess.Popen | None = None
    self._ffmpeg_queue: queue.Queue | None = None
    self._ffmpeg_thread: threading.Thread | None = None
    self._ffmpeg_stop_event: threading.Event | None = None
    self._textures: dict[str, rl.Texture] = {}
    self._target_fps: int = _DEFAULT_FPS
    self._frame = 0
    self._window_close_requested = False
    self._nav_stack: list[Widget] = []
    self._nav_stack_ticks: list[Callable[[], None]] = []
    self._nav_stack_widgets_to_render = 1 if self.big_ui() else 2

    self._mouse = MouseState(self._scale)
    self._mouse_events: list[MouseEvent] = []
    self._last_mouse_event: MouseEvent = MouseEvent(MousePos(0, 0), 0, False, False, False, 0.0)

    self._should_render = True

    # Debug variables
    self._mouse_history: deque[MousePosWithTime] = deque(maxlen=MOUSE_THREAD_RATE)
    self._show_touches = SHOW_TOUCHES
    self._show_fps = SHOW_FPS
    self._dim_color = rl.BLANK
    self._grid_size = GRID_SIZE
    self._profile_render_frames = PROFILE_RENDER
    self._render_profiler = None
    self._render_profile_start_time = None

    GuiApplicationExt.__init__(self)

  @property
  def frame(self):
    return self._frame

  def set_show_touches(self, show: bool):
    self._show_touches = show

  def set_show_fps(self, show: bool):
    self._show_fps = show

  def set_dim(self, dim: float):
    """darken the whole screen, from 0 to 1"""
    self._dim_color = rl.Color(0, 0, 0, round(255 * min(max(dim, 0.0), 1.0)))

  @property
  def show_touches(self) -> bool:
    return self._show_touches

  @property
  def target_fps(self):
    return self._target_fps

  def request_close(self):
    self._window_close_requested = True

  def init_window(self, title: str, fps: int = _DEFAULT_FPS):
    with self._startup_profile_context():
      def _close(sig, frame):
        # between frames: raylib can't draw once closed, and an exit raised inside one of its callbacks is dropped.
        # a second signal ends it anyway
        self.request_close()
        signal.signal(sig, signal.SIG_DFL)
      signal.signal(signal.SIGINT, _close)
      signal.signal(signal.SIGTERM, _close)
      atexit.register(self.close)

      if ENABLE_VSYNC:
        rl.set_config_flags(rl.ConfigFlags.FLAG_VSYNC_HINT)

      rl.init_window(self._scaled_width, self._scaled_height, title)
      # past window setup, raylib logs every file, image and texture it loads at INFO (~450 lines, 330 kB per UI start).
      # keep the setup lines, forward only warnings and errors from here on
      rl.set_trace_log_level(rl.TraceLogLevel.LOG_WARNING)

      if self._scale != 1.0:
        rl.set_mouse_scale(1 / self._scale, 1 / self._scale)

      if RECORD:
        output_fps = fps * RECORD_SPEED
        ffmpeg_args = [
          'ffmpeg',
          '-v', 'warning',          # Reduce ffmpeg log spam
          '-nostats',               # Suppress encoding progress
          '-f', 'rawvideo',         # Input format
          '-pix_fmt', 'rgba',       # Input pixel format
          '-s', 'x'.join(map(str, rl.cpu.screen().shape[1::-1])),  # Input resolution
          '-r', str(fps),           # Input frame rate
          '-i', 'pipe:0',           # Input from stdin
          '-vf', 'vflip,format=yuv420p',  # The screen's rows are bottom up: flip vertically and convert to yuv420p
          '-r', str(output_fps),    # Output frame rate (for speed multiplier)
          '-c:v', 'libx264',
          '-preset', 'veryfast',
          '-crf', str(RECORD_QUALITY)
        ]
        if RECORD_BITRATE:
          # NOTE: custom bitrate overrides crf setting
          ffmpeg_args += ['-b:v', RECORD_BITRATE, '-maxrate', RECORD_BITRATE, '-bufsize', RECORD_BITRATE]
        ffmpeg_args += [
          '-y',                     # Overwrite existing file
          '-f', 'mp4',              # Output format
          RECORD_OUTPUT,            # Output file path
        ]
        self._ffmpeg_proc = subprocess.Popen(ffmpeg_args, stdin=subprocess.PIPE)
        self._ffmpeg_queue = queue.Queue(maxsize=60)  # Buffer up to 60 frames
        self._ffmpeg_stop_event = threading.Event()
        self._ffmpeg_thread = threading.Thread(target=self._ffmpeg_writer_thread, daemon=True)
        self._ffmpeg_thread.start()

      # four display runs slightly faster than 60 FPS, let it dictate rate so we don't drift and drop frames
      vblank_control = HARDWARE.get_device_type() == 'mici'
      rl.set_target_fps(0 if OFFSCREEN or vblank_control else fps)

      self._target_fps = fps
      self._load_fonts()
      self._patch_text_functions()
      self._patch_scissor_mode()

      if not PC:
        self._mouse.start()

  @contextmanager
  def _startup_profile_context(self):
    if "PROFILE_STARTUP" not in os.environ:
      yield
      return

    import cProfile
    import io
    import pstats

    profiler = cProfile.Profile()
    start_time = time.monotonic()
    profiler.enable()

    # do the init
    yield

    profiler.disable()
    elapsed_ms = (time.monotonic() - start_time) * 1e3

    stats_stream = io.StringIO()
    pstats.Stats(profiler, stream=stats_stream).sort_stats("cumtime").print_stats(25)
    print("\n=== Startup profile ===")
    print(stats_stream.getvalue().rstrip())

    green = "\033[92m"
    reset = "\033[0m"
    print(f"{green}UI window ready in {elapsed_ms:.1f} ms{reset}")
    sys.exit(0)

  def _ffmpeg_writer_thread(self):
    """Background thread that writes frames to ffmpeg."""
    assert self._ffmpeg_queue is not None and self._ffmpeg_stop_event is not None
    assert self._ffmpeg_proc is not None and self._ffmpeg_proc.stdin is not None
    while True:
      try:
        data = self._ffmpeg_queue.get(timeout=1.0)
        if data is None:  # Sentinel to stop
          break
        self._ffmpeg_proc.stdin.write(data)
      except queue.Empty:
        if self._ffmpeg_stop_event.is_set():
          break
        continue
      except Exception:
        break

  def push_widget(self, widget: "Widget"):
    if widget in self._nav_stack:
      cloudlog.warning("Widget already in stack, cannot push again!")
      return

    # disable previous widget to prevent input processing
    if len(self._nav_stack) > 0:
      prev_widget = self._nav_stack[-1]
      # TODO: change these to touch_valid
      prev_widget.set_enabled(False)

    self._nav_stack.append(widget)
    widget.show_event()
    widget.set_enabled(True)

  def pop_widget(self, idx: int | None = None):
    # Pops widget instantly without animation
    if len(self._nav_stack) < 2:
      cloudlog.warning("At least one widget should remain on the stack, ignoring pop!")
      return

    idx_to_pop = len(self._nav_stack) - 1 if idx is None else idx
    if idx_to_pop <= 0 or idx_to_pop >= len(self._nav_stack):
      cloudlog.warning(f"Invalid index {idx_to_pop} to pop, ignoring!")
      return

    # only re-enable previous widget if popping top widget
    if idx_to_pop == len(self._nav_stack) - 1:
      prev_widget = self._nav_stack[idx_to_pop - 1]
      prev_widget.set_enabled(True)

    widget = self._nav_stack.pop(idx_to_pop)
    widget.hide_event()

  def pop_widgets_to(self, widget: object, callback: Callable[[], None] | None = None, instant: bool = False):
    # Pops middle widgets instantly without animation then dismisses top, animated out if NavWidget
    if widget not in self._nav_stack:
      cloudlog.warning("Widget not in stack, cannot pop to it!")
      return

    # Nothing to pop, ensure we still run callback
    top_widget = self._nav_stack[-1]
    if top_widget == widget:
      if callback:
        callback()
      return

    # instantly pop widgets in between, then dismiss top widget for animation
    while len(self._nav_stack) > 1 and self._nav_stack[-2] != widget:
      self.pop_widget(len(self._nav_stack) - 2)

    if not instant:
      top_widget.dismiss(callback)
    else:
      self.pop_widget()

  def get_active_widget(self):
    if len(self._nav_stack) > 0:
      return self._nav_stack[-1]
    return None

  def widget_in_stack(self, widget: object) -> bool:
    return widget in self._nav_stack

  def add_nav_stack_tick(self, tick_function: Callable[[], None]):
    if tick_function not in self._nav_stack_ticks:
      self._nav_stack_ticks.append(tick_function)

  def remove_nav_stack_tick(self, tick_function: Callable[[], None]):
    if tick_function in self._nav_stack_ticks:
      self._nav_stack_ticks.remove(tick_function)

  def set_should_render(self, should_render: bool):
    self._should_render = should_render

  def texture(self, asset_path: str, width: float | None = None, height: float | None = None,
              alpha_premultiply=False, keep_aspect_ratio=True, flip_x: bool = False) -> rl.Texture:
    if width is not None:
      width = round(width)
    if height is not None:
      height = round(height)

    cache_key = f"{asset_path}_{width}_{height}_{alpha_premultiply}_{keep_aspect_ratio}_{flip_x}"
    if cache_key in self._textures:
      return self._textures[cache_key]

    with as_file(ASSETS_DIR.joinpath(asset_path)) as fspath:
      image_obj = self._load_image_from_path(fspath.as_posix(), width, height, alpha_premultiply, keep_aspect_ratio, flip_x)
      texture_obj = self._load_texture_from_image(image_obj)

    # Set logical size so widget layout math stays at 1x coordinates
    if self._scale != 1.0 and width is not None and height is not None:
      texture_obj.width = width
      texture_obj.height = height

    self._textures[cache_key] = texture_obj
    return texture_obj

  def _load_image_from_path(self, image_path: str, width: int | None = None, height: int | None = None,
                            alpha_premultiply: bool = False, keep_aspect_ratio: bool = True, flip_x: bool = False) -> rl.Image:
    """Load and resize an image, storing it for later automatic unloading."""
    image = rl.load_image(image_path)

    if alpha_premultiply:
      rl.image_alpha_premultiply(image)

    # Scale up load size for sharper rendering, capped at source resolution
    if self._scale != 1.0 and width is not None and height is not None:
      width = min(int(width * self._scale), image.width)
      height = min(int(height * self._scale), image.height)

    if width is not None and height is not None:
      same_dimensions = image.width == width and image.height == height

      # Resize with aspect ratio preservation if requested
      if not same_dimensions:
        if keep_aspect_ratio:
          orig_width = image.width
          orig_height = image.height

          scale_width = width / orig_width
          scale_height = height / orig_height

          # Calculate new dimensions
          scale = min(scale_width, scale_height)
          new_width = int(orig_width * scale)
          new_height = int(orig_height * scale)

          rl.image_resize(image, new_width, new_height)
        else:
          rl.image_resize(image, width, height)
    else:
      assert keep_aspect_ratio, "Cannot resize without specifying width and height"

    if flip_x:
      rl.image_flip_horizontal(image)

    return image

  def _load_texture_from_image(self, image: rl.Image) -> rl.Texture:
    """Make a texture from the image and unload the image."""
    texture = rl.load_texture_from_image(image)
    # Set texture filtering to smooth the result
    rl.set_texture_filter(texture, rl.TextureFilter.TEXTURE_FILTER_BILINEAR)
    # prevent artifacts from wrapping coordinates
    rl.set_texture_wrap(texture, rl.TextureWrap.TEXTURE_WRAP_CLAMP)

    rl.unload_image(image)
    return texture

  def close_ffmpeg(self):
    if self._ffmpeg_thread is not None:
      # Signal thread to stop, send sentinel, then wait for it to drain
      assert self._ffmpeg_stop_event is not None and self._ffmpeg_queue is not None
      self._ffmpeg_stop_event.set()
      self._ffmpeg_queue.put(None)
      self._ffmpeg_thread.join(timeout=30)

    if self._ffmpeg_proc is not None:
      assert self._ffmpeg_proc.stdin is not None
      self._ffmpeg_proc.stdin.flush()
      self._ffmpeg_proc.stdin.close()
      try:
        self._ffmpeg_proc.wait(timeout=30)
      except subprocess.TimeoutExpired:
        self._ffmpeg_proc.terminate()
        self._ffmpeg_proc.wait()

  def close(self):
    if not rl.is_window_ready():
      return

    for texture in self._textures.values():
      rl.unload_texture(texture)
    self._textures = {}

    for font in self._fonts.values():
      rl.unload_font(font)
    self._fonts = {}
    for font in self._fallback_fonts.values():
      rl.unload_font(font)
    self._fallback_fonts = {}

    if not PC:
      self._mouse.stop()

    self.close_ffmpeg()

    rl.close_window()

  @property
  def mouse_events(self) -> list[MouseEvent]:
    return self._mouse_events

  @property
  def last_mouse_event(self) -> MouseEvent:
    return self._last_mouse_event

  def render(self):
    try:
      if self._profile_render_frames > 0:
        import cProfile
        self._render_profiler = cProfile.Profile()
        self._render_profile_start_time = time.monotonic()
        self._render_profiler.enable()

      while not (self._window_close_requested or rl.window_should_close()):
        frame_start = time.monotonic()

        if PC:
          # Thread is not used on PC, need to manually add mouse events
          self._mouse._handle_mouse_event()

        # Store all mouse events for the current frame
        self._mouse_events = self._mouse.get_events()
        # ignore additional fingers to avoid jumping
        for mouse_event in self._mouse_events:
          if mouse_event.slot == 0:
            self._last_mouse_event = mouse_event

        # Skip rendering when screen is off
        if not self._should_render:
          if PC:
            rl.poll_input_events()
          time.sleep(1 / self._target_fps)
          yield False, 0.0, 0.0
          continue

        rl.begin_drawing()
        rl.clear_background(rl.BLACK)

        if self._scale != 1.0:
          rl.rl_push_matrix()
          rl.rl_scalef(self._scale, self._scale, 1.0)

        # Allow a Widget to still run a function regardless of the stack depth
        for tick in self._nav_stack_ticks:
          tick()

        # Only render top widgets, and none under one covering the screen
        widgets = self._nav_stack[-self._nav_stack_widgets_to_render:]
        if widgets and widgets[-1].covers_screen:
          widgets = widgets[-1:]
        for widget in widgets:
          widget.render(rl.Rectangle(0, 0, self.width, self.height))

        frame_time = rl.get_frame_time()
        cpu_time = time.monotonic() - frame_start
        yield True, frame_time, cpu_time

        if self._scale != 1.0:
          rl.rl_pop_matrix()

        if self._dim_color.a > 0:
          rl.draw_rectangle(0, 0, self._scaled_width, self._scaled_height, self._dim_color)

        if RECORD and self._ffmpeg_queue is not None:
          self._ffmpeg_queue.put(rl.cpu.screen().tobytes())  # Async write via background thread

        if BURN_IN_MODE:
          screen = rl.cpu.screen()
          screen[:] = BURN_IN_COLORS[screen[..., 2]]

        if self._show_fps:
          rl.draw_fps(10, 10)

        if self._show_touches:
          self._draw_touch_points()

        if self._show_mouse_coords:
          self._draw_mouse_coordinates(gui_app.font(FontWeight.SEMI_BOLD))

        if self._grid_size > 0:
          self._draw_grid()

        rl.end_drawing()

        self._frame += 1

        if self._profile_render_frames > 0 and self._frame >= self._profile_render_frames:
          self._output_render_profile()
    except KeyboardInterrupt:
      pass

  def font(self, font_weight: FontWeight = FontWeight.NORMAL) -> rl.Font:
    return self._fonts[font_weight]

  @property
  def font_chars(self) -> set[str]:
    return self._font_chars

  def fallback_font(self) -> rl.Font:
    language = multilang.language
    if language not in self._fallback_fonts:
      chars = set(map(chr, range(32, 127))) | set(EXTRA_FONT_CHARS)
      chars.update(TRANSLATIONS_DIR.joinpath(f"app_{language}.po").read_text(encoding="utf-8"))
      codepoints = sorted(map(ord, chars))
      if language == "zh-CHT":
        # raylib searches glyphs in order, so the rarely used characters go last
        codepoints += sorted(set(map(ord, ZH_CHT_CHARS)) - set(codepoints))
      with as_file(FONT_DIR) as fspath:
        font = rl.load_font_ex((fspath / NOTO_FONTS[language]).as_posix(), 48,
                               codepoints, len(codepoints))
      rl.set_texture_filter(font.texture, rl.TextureFilter.TEXTURE_FILTER_BILINEAR)
      self._fallback_fonts[language] = font
    return self._fallback_fonts[language]

  @property
  def width(self):
    return self._width

  @property
  def height(self):
    return self._height

  def _load_fonts(self):
    base_chars = set(map(chr, range(32, 127))) | set(EXTRA_FONT_CHARS)
    unifont_chars = set(base_chars)
    for language, code in multilang.languages.items():
      unifont_chars.update(language)
      if code not in FONT_FALLBACK_LANGUAGES:
        base_chars.update(TRANSLATIONS_DIR.joinpath(f"app_{code}.po").read_text(encoding="utf-8"))

    self._font_chars = base_chars
    for font_weight_file in FontWeight:
      with as_file(FONT_DIR) as fspath:
        unifont = font_weight_file == FontWeight.UNIFONT
        codepoints = sorted(map(ord, unifont_chars if unifont else base_chars))
        font = rl.load_font_ex((fspath / font_weight_file).as_posix(), 16 if unifont else 200,
                               codepoints, len(codepoints))
        if font_weight_file != FontWeight.UNIFONT:
          rl.set_texture_filter(font.texture, rl.TextureFilter.TEXTURE_FILTER_BILINEAR)
        self._fonts[font_weight_file] = font
    if multilang.requires_font_fallback():
      self.fallback_font()

  def _patch_text_functions(self):
    # Wrap raylib text APIs to apply a global text size scale so our px sizes match Qt
    orig_draw_text_ex = vars(rl).setdefault("_orig_draw_text_ex", rl.draw_text_ex)

    def _draw_text_ex_scaled(font, text, position, font_size, spacing, tint):
      font = font_fallback(font)
      return orig_draw_text_ex(font, text, position, font_size * FONT_SCALE, spacing, tint)

    vars(rl).update(draw_text_ex=_draw_text_ex_scaled)

  def _patch_scissor_mode(self):
    if self._scale == 1.0:
      return

    orig_begin_scissor_mode = vars(rl).setdefault("_orig_begin_scissor_mode", rl.begin_scissor_mode)

    def _begin_scissor_mode_scaled(x, y, width, height):
      return orig_begin_scissor_mode(
        int(x * self._scale), int(y * self._scale),
        int(math.ceil(width * self._scale)), int(math.ceil(height * self._scale)))

    vars(rl).update(begin_scissor_mode=_begin_scissor_mode_scaled)

  def _set_log_callback(self):
    def trace_log_callback(log_level, text_str):
      if log_level == rl.TraceLogLevel.LOG_ERROR:
        cloudlog.error(f"raylib: {text_str}")
      elif log_level == rl.TraceLogLevel.LOG_WARNING:
        cloudlog.warning(f"raylib: {text_str}")
      elif log_level == rl.TraceLogLevel.LOG_INFO:
        cloudlog.info(f"raylib: {text_str}")
      elif log_level == rl.TraceLogLevel.LOG_DEBUG:
        cloudlog.debug(f"raylib: {text_str}")
      else:
        cloudlog.error(f"raylib: Unknown level {log_level}: {text_str}")

    # ensure we get all the logs forwarded to us
    rl.set_trace_log_level(rl.TraceLogLevel.LOG_DEBUG)

    # Store callback reference
    self._trace_log_callback = trace_log_callback
    rl.set_trace_log_callback(self._trace_log_callback)

  def _draw_touch_points(self):
    current_time = time.monotonic()

    for mouse_event in self._mouse_events:
      if mouse_event.left_pressed:
        self._mouse_history.clear()
      self._mouse_history.append(MousePosWithTime(mouse_event.pos.x * self._scale, mouse_event.pos.y * self._scale, current_time))

    # Remove old touch points that exceed the timeout
    while self._mouse_history and (current_time - self._mouse_history[0].t) > TOUCH_HISTORY_TIMEOUT:
      self._mouse_history.popleft()

    if self._mouse_history:
      mouse_pos = self._mouse_history[-1]
      rl.draw_circle(int(mouse_pos.x), int(mouse_pos.y), 15, rl.RED)
      for idx, mouse_pos in enumerate(self._mouse_history):
        perc = idx / len(self._mouse_history)
        color = rl.Color(min(int(255 * (1.5 - perc)), 255), int(min(255 * (perc + 0.5), 255)), 50, 255)
        rl.draw_circle(int(mouse_pos.x), int(mouse_pos.y), 5, color)

  def _draw_grid(self):
    grid_color = rl.Color(60, 60, 60, 255)
    # Draw vertical lines
    x = 0
    while x <= self._scaled_width:
      rl.draw_line(x, 0, x, self._scaled_height, grid_color)
      x += self._grid_size
    # Draw horizontal lines
    y = 0
    while y <= self._scaled_height:
      rl.draw_line(0, y, self._scaled_width, y, grid_color)
      y += self._grid_size

  def _output_render_profile(self):
    import io
    import pstats

    assert self._render_profiler is not None
    self._render_profiler.disable()
    assert self._render_profile_start_time is not None
    elapsed_ms = (time.monotonic() - self._render_profile_start_time) * 1e3
    avg_frame_time = elapsed_ms / self._frame if self._frame > 0 else 0

    stats_stream = io.StringIO()
    pstats.Stats(self._render_profiler, stream=stats_stream).sort_stats("cumtime").print_stats(PROFILE_STATS)
    print("\n=== Render loop profile ===")
    print(stats_stream.getvalue().rstrip())

    green = "\033[92m"
    reset = "\033[0m"
    print(f"\n{green}Rendered {self._frame} frames in {elapsed_ms:.1f} ms{reset}")
    print(f"{green}Average frame time: {avg_frame_time:.2f} ms ({1000/avg_frame_time:.1f} FPS){reset}")
    sys.exit(0)

  def _calculate_auto_scale(self) -> float:
     # Create temporary window to query monitor info
    rl.init_window(1, 1, "")
    w, h = rl.get_monitor_width(0), rl.get_monitor_height(0)
    rl.close_window()

    if w == 0 or h == 0 or (w >= self._width and h >= self._height):
      return 1.0

    # Apply 0.95 factor for window decorations/taskbar margin
    return max(0.3, min(w / self._width, h / self._height) * 0.95)

  @staticmethod
  def _default_width() -> int:
    return 2160 if GuiApplication.big_ui() else 536

  @staticmethod
  def _default_height() -> int:
    return 1080 if GuiApplication.big_ui() else 240

  @staticmethod
  def big_ui() -> bool:
    return HARDWARE.get_device_type() in ('tici', 'tizi') or BIG_UI


gui_app = GuiApplication()

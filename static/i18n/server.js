// Messages that survey_monitor.py, survey.py and webserver.py send in English.
// Keys must match the server text exactly; {name} matches any value.
export default {
  // phone.py
  'The phone is not tracking. Check the Wisp app, then align again.': {
    zh: '手机没有在追踪。请检查 Wisp app，然后重新对齐。',
    ja: 'iPhone がトラッキングしていません。Wisp アプリを確認してから、もう一度位置合わせしてください。',
  },
  // survey_monitor.py
  'Invalid survey action.': {
    zh: '无效的测绘操作。',
    ja: '無効な測量操作です。',
  },
  'Start the survey first.': {
    zh: '请先开始测绘。',
    ja: '先に測量を開始してください。',
  },
  'Finish or cancel the current station first.': {
    zh: '请先完成或取消当前测点。',
    ja: '先に現在の測定点を完了するか、キャンセルしてください。',
  },
  'Scanning is paused. Retry it first.': {
    zh: '扫描已暂停，请先重试。',
    ja: 'スキャンが一時停止しています。先に再試行してください。',
  },
  'The selected Wi-Fi has not been seen yet. Wait for the next scan.': {
    zh: '暂未收到所选 Wi-Fi，请等待新一轮扫描。',
    ja: '選択した Wi-Fi をまだ受信していません。次のスキャンをお待ちください。',
  },
  'Scan failed. Please retry.': {
    zh: '扫描失败，请重试。',
    ja: 'スキャンに失敗しました。再試行してください。',
  },

  // survey.py
  'Select 1 to {max} different Wi-Fi IDs.': {
    zh: '请选择 1 至 {max} 个不同的 Wi-Fi 标识。',
    ja: '異なる Wi-Fi 識別子を 1〜{max} 個選択してください。',
  },
  'Enter X, Y and Z in metres, between −500 and 500.': {
    zh: '请按米填写 X、Y 和 Z，范围为 −500 到 500。',
    ja: 'X・Y・Z を −500〜500 の範囲でメートル単位で入力してください。',
  },
  'Keep at most {max} stations. Remove stations you no longer need first.': {
    zh: '最多保留 {max} 个测点。请先移除不需要的点。',
    ja: '測定点は最大 {max} 個までです。先に不要な測定点を削除してください。',
  },
  'Too close to an existing station. Choose another spot or height, ideally at least 2 m away.': {
    zh: '离已有测点太近。请换个位置或高度，建议相隔 2 米以上。',
    ja: '既存の測定点に近すぎます。2 m 以上離れた別の場所または高さを選んでください。',
  },
  'Cannot read .wisp-survey.json. The original file was left untouched. Back it up, check it, then restart.': {
    zh: '无法读取 .wisp-survey.json，已保护原文件。请备份并检查文件后重启。',
    ja: '.wisp-survey.json を読み込めません。元のファイルはそのまま保護しています。バックアップして内容を確認してから再起動してください。',
  },
  'Capture cancelled. Earlier stations were kept.': {
    zh: '已取消本次采集，之前的测点已保留。',
    ja: '今回の計測をキャンセルしました。これまでの測定点は保持されています。',
  },
  'Wait for the current station to finish, or cancel this capture first.': {
    zh: '请先等待当前测点完成，或取消本次采集。',
    ja: '現在の測定点の完了を待つか、今回の計測をキャンセルしてください。',
  },
  'Stations already exist. Clear them before changing routers.': {
    zh: '已有测点，请先清空测点再更换路由器。',
    ja: '測定点がすでにあります。ルーターを変更する前に測定点をクリアしてください。',
  },
  'Select Wi-Fi found in this scan.': {
    zh: '请选择本次扫描发现的 Wi-Fi。',
    ja: '今回のスキャンで見つかった Wi-Fi を選択してください。',
  },
  'Select at least one fixed Wi-Fi first.': {
    zh: '请先选择至少一个固定的 Wi-Fi。',
    ja: '先に固定された Wi-Fi を 1 つ以上選択してください。',
  },
  'Invalid station coordinates.': {
    zh: '无效的测点坐标。',
    ja: '測定点の座標が無効です。',
  },
  'That station no longer exists.': {
    zh: '测点已经不存在。',
    ja: 'その測定点はもう存在しません。',
  },
  'Capture timed out and the station was not saved. Check the selected signals and retry.': {
    zh: '采集超时，该点未保存。请检查所选信号后重试。',
    ja: '計測がタイムアウトしたため、この測定点は保存されませんでした。選択した信号を確認して再試行してください。',
  },
  'No router reached 3 valid readings, so the station was not saved. Retry where the signal is steady.': {
    zh: '没有路由器达到 3 次有效读数，该点未保存。请在信号稳定处重试。',
    ja: '有効な読み取りが 3 回に達したルーターがないため、この測定点は保存されませんでした。信号が安定した場所で再試行してください。',
  },
  'P{n} saved. {ok}/{total} targets have enough readings.': {
    zh: 'P{n} 已保存，{ok}/{total} 个目标有足够读数。',
    ja: 'P{n} を保存しました。{ok}/{total} 個の対象で十分な読み取りがあります。',
  },

  // webserver.py
  'Cannot save. Check file permissions.': {
    zh: '无法保存，请检查文件权限。',
    ja: '保存できません。ファイルの権限を確認してください。',
  },
};

// Messages that room.py, survey.py and webserver.py send in English.
// Keys must match the server text exactly; {name} matches any value.
export default {
  // room.py
  'Check the map size, zone count and number of routers.': {
    zh: '检查地图尺寸、分区数和路由器数量。',
    ja: 'マップのサイズ、エリア数、ルーター数を確認してください。',
  },
  'The receiver must be inside the room, 0 to 6 m above the floor.': {
    zh: '接收端应在房间内，高度为 0 至 6 米。',
    ja: '受信機は部屋の中、床から 0〜6 m の高さに置いてください。',
  },
  'Leave access point coordinates empty, or fill in all of x, y and z between -500 and 500 m.': {
    zh: '接入点坐标可留空，或完整填写 x、y、z，范围为 -500 至 500 米。',
    ja: 'アクセスポイントの座標は空欄にするか、x・y・z をすべて -500〜500 m の範囲で入力してください。',
  },
  'Invalid or duplicate access point ID.': {
    zh: '接入点标识无效或重复。',
    ja: 'アクセスポイントの識別子が無効か、重複しています。',
  },
  'Cannot read the local map file. Back up .wisp-room.json, then set up the room again.': {
    zh: '无法读取本地地图文件。请先备份 .wisp-room.json，再重新设置。',
    ja: 'ローカルのマップファイルを読み込めません。.wisp-room.json をバックアップしてから、部屋を設定し直してください。',
  },
  'Invalid survey action.': {
    zh: '无效的测绘操作。',
    ja: '無効な測量操作です。',
  },
  'Finish or cancel the room map capture first.': {
    zh: '请先完成或取消空间定位的采集。',
    ja: '先に位置推定の収集を完了するか、キャンセルしてください。',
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
  'A router survey is in progress. Put the Mac back in place and end the survey first.': {
    zh: '正在测绘路由器，请先将 Mac 放回原位并结束测绘。',
    ja: 'ルーター測量中です。Mac を元の位置に戻し、先に測量を終了してください。',
  },
  'Invalid command.': {
    zh: '无效指令',
    ja: '無効なコマンドです。',
  },
  'Finish or cancel the current capture first.': {
    zh: '请先完成或取消当前采集。',
    ja: '先に現在の収集を完了するか、キャンセルしてください。',
  },
  'Scan and select identifiable access points first.': {
    zh: '请先扫描并选择可识别的接入点。',
    ja: '先にスキャンして、識別できるアクセスポイントを選択してください。',
  },
  'Changing the layout requires new captures. Confirm to clear the existing fingerprints.': {
    zh: '改变布局需要重新采集。请确认清除已有指纹。',
    ja: 'レイアウトを変更すると再収集が必要です。既存のフィンガープリントの削除を確認してください。',
  },
  'That zone does not exist.': {
    zh: '分区不存在。',
    ja: 'そのエリアは存在しません。',
  },
  'At least 3 access points are needed, and at least two thirds of the selected signals must be usable.': {
    zh: '至少需要 3 个接入点，且已选信号中至少有三分之二可用。',
    ja: 'アクセスポイントが 3 台以上必要で、選択した信号の 3 分の 2 以上が使用可能である必要があります。',
  },
  'Capture the empty-room baseline first.': {
    zh: '请先采集空房基线。',
    ja: '先に無人の部屋のベースラインを収集してください。',
  },
  'No fingerprint for that zone.': {
    zh: '没有该分区的指纹。',
    ja: 'そのエリアのフィンガープリントはありません。',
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
  'Enter X and Y in metres, between −500 and 500.': {
    zh: '请按米填写 X 和 Y，范围为 −500 到 500。',
    ja: 'X と Y を −500〜500 の範囲でメートル単位で入力してください。',
  },
  'Keep at most {max} stations. Remove stations you no longer need first.': {
    zh: '最多保留 {max} 个测点。请先移除不需要的点。',
    ja: '測定点は最大 {max} 個までです。先に不要な測定点を削除してください。',
  },
  'Too close to an existing station. Choose another spot, ideally at least 2 m away.': {
    zh: '离已有测点太近。请换个位置，建议相隔 2 米以上。',
    ja: '既存の測定点に近すぎます。2 m 以上離れた別の場所を選んでください。',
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

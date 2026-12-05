# 反挤压显示 / Anamorphic desqueeze

反挤压显示属于 `video-recording` 组，与 N-RAW 3:2、ProRes 和 H.265 档位同组，随七组全选固件一起安装。构建命令不带功能组参数：`python patch.py Z_8_0311.bin --version 04.47 --tag p0 --output build/all`。视频拍摄菜单增加反挤压选项：**关闭、1.25×、1.30×、1.33×、1.50×、1.60×、1.80×、2.00×**，倍率按视频拍摄菜单库保存。

## 使用方法

1. 按录像需要选择文件类型、画幅和帧率。
2. 在“反挤压”中选择镜头的压缩倍率。
3. 录制时按反挤压后的比例构图；后期对原始录像使用相同倍率。
4. 回放其他镜头拍摄的片段时，切换到对应倍率或关闭。

该功能调整后屏／取景器显示窗口，以及 AF 框、亮起的对焦点、触控映射、放大导航和影片回放几何。**录像文件保留原始像素比例**，画幅仍由录像模式决定。回放使用当前倍率。

亮起的对焦点同样按倍率修正位置，已用全选包在机身上确认。验证范围见[当前记录](validation.md)。

## English

Anamorphic desqueeze belongs to the `video-recording` group, together with N-RAW 3:2 and the ProRes and H.265 grades, and ships in the one firmware that carries all seven groups. The build command takes no feature group argument: `python patch.py Z_8_0311.bin --version 04.47 --tag p0 --output build/all`. The menu provides Off, 1.25×, 1.30×, 1.33×, 1.50×, 1.60×, 1.80× and 2.00×, stored per movie shooting bank.

Choose the lens's squeeze factor, compose using the corrected preview, and apply the same factor in post. The function adjusts display windows, AF overlays including lit points, touch coordinates, magnification navigation and movie playback. Recorded pixels keep their original geometry. Playback follows the currently selected factor.

Lit AF points are repositioned for the factor as well; the camera tester confirmed them with the combined firmware. See [validation](validation.md).

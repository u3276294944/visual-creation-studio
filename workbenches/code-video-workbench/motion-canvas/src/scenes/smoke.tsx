import {Circle, Rect, Txt, makeScene2D} from '@motion-canvas/2d';
import {all, createRef, easeInOutCubic, waitFor} from '@motion-canvas/core';

export default makeScene2D(function* (view) {
  const shape = createRef<Rect>();
  const dot = createRef<Circle>();

  view.add(
    <Rect size="100%" fill="#101827">
      <Txt text="二维时间轴" y={-225} fill="#f4f6fd" fontFamily="PingFang SC" fontSize={56} />
      <Rect y={155} width={650} height={4} radius={2} fill="#30466b" />
      <Rect ref={shape} size={154} radius={24} y={-20} x={-220}
        fill="#256773" stroke="#69dbdc" lineWidth={4} />
      <Circle ref={dot} size={22} y={155} x={-220} fill="#ffce73" />
    </Rect>,
  );

  yield* all(
    shape().x(220, 1.65, easeInOutCubic),
    shape().rotation(180, 1.65, easeInOutCubic),
    dot().x(220, 1.65, easeInOutCubic),
  );
  yield* waitFor(0.35);
});

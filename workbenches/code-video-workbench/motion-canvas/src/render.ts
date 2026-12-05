import {Renderer, RendererResult, Vector2} from '@motion-canvas/core';
import project from './project?project';

declare global {
  interface Window {
    exportMotionCanvas: (name: string) => Promise<void>;
  }
}

window.exportMotionCanvas = async (name) => {
  const renderer = new Renderer(project);
  const errors: string[] = [];
  const stopLogging = project.logger.onLogged.subscribe((entry) => {
    if (entry.level === 'error') errors.push([entry.message, entry.remarks].filter(Boolean).join(' '));
  });
  const completion = new Promise<RendererResult>((resolve) => {
    renderer.onFinished.subscribe(resolve);
  });

  try {
    await renderer.render({
      ...project.meta.getFullRenderingSettings(),
      name,
      size: new Vector2(1280, 720),
      fps: 24,
      range: [0, 47 / 24],
      exporter: {
        name: '@motion-canvas/ffmpeg',
        options: {fastStart: true, includeAudio: false},
      },
    });
    const result = await completion;
    if (result !== RendererResult.Success) {
      throw new Error(errors.join('\n') || 'Motion Canvas export did not finish.');
    }
  } finally {
    stopLogging();
  }
};

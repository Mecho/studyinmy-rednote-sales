async function creatorFlow(page, { site, nickname, action, draft }) {
  page.setDefaultTimeout(6500);
  const manager = site + '/new/note-manager';
  const signedIn = async (tab) => {
    if (new URL(tab.url()).origin !== site) return false;
    return tab.getByText(nickname, { exact: true }).first()
      .waitFor({ timeout: 6500 }).then(() => true, () => false);
  };

  if (action === 'verify') {
    const tab = await page.context().newPage();
    let leaveOpen = false;
    try {
      await tab.goto(manager, { waitUntil: 'domcontentloaded' });
      if (!await signedIn(tab)) return { state: 'check_login_or_account' };
      const search = tab.getByPlaceholder('搜索已发布的笔记');
      await search.fill(draft.title);
      await search.press('Enter');
      const cards = tab.locator('.note-card__title').and(tab.getByText(draft.title, { exact: true }));
      const empty = tab.getByText('没有找到相关笔记', { exact: true });
      await cards.or(empty).first().waitFor({ timeout: 4500 }).catch(() => {});
      const count = await cards.count();
      // Titles can be shared by different units. The account holder verifies the match.
      leaveOpen = true;
      return { state: count ? 'title_matches' : 'unconfirmed', exact_title_matches: count };
    } finally {
      if (!leaveOpen) await tab.close();
    }
  }

  const title = page.getByPlaceholder('填写标题会有更多赞哦');
  const composer = page.locator('.tiptap[contenteditable="true"]');
  const normalize = (text) => text.replace(/\s+/g, ' ').trim();
  if (action === 'handoff' || action === 'watch') {
    if (!page.url().startsWith(site + '/publish/publish') || !await title.isVisible()) {
      return { state: 'editor_not_open' };
    }
    if (!await signedIn(page)) return { state: 'check_login_or_account' };
    const bodyText = await composer.evaluate((element) => {
      const copy = element.cloneNode(true);
      copy.querySelectorAll('a.tiptap-topic[data-topic]').forEach((tag) => tag.remove());
      return Array.from(copy.childNodes).map((node) => node.textContent).join('\n');
    });
    if (await title.inputValue() !== draft.title || normalize(bodyText) !== normalize(draft.body)) {
      return { state: 'editor_does_not_match' };
    }
    if (action === 'watch') {
      const scheduled = page.getByText('定时发布成功', { exact: true }).filter({ visible: true });
      const submitted = page.getByText('发布成功', { exact: true }).filter({ visible: true });
      const receipt = scheduled.or(submitted).first();
      if (await receipt.isVisible()) return { state: 'pending' };
      const text = await receipt.innerText({ timeout: 45000 }).catch(() => '');
      if (text.trim() === '定时发布成功') return { state: 'scheduled' };
      return { state: text.trim() === '发布成功' ? 'submitted' : 'pending' };
    }
    const imageTotal = page.getByText('图片编辑', { exact: true }).locator('..')
      .getByText(new RegExp('^' + draft.images.length + '/\\d+$'));
    if (!await imageTotal.isVisible()) return { state: 'image_count_unconfirmed' };
    const publish = page.getByRole('button', { name: /^(发布|定时发布)$/, disabled: false })
      .or(page.locator('xhs-publish-btn[submit-disabled="false"]')).filter({ visible: true }).first();
    if (!await publish.waitFor({ timeout: 6500 }).then(() => true, () => false)) {
      return { state: 'publish_control_unavailable' };
    }
    await page.bringToFront();
    await publish.scrollIntoViewIfNeeded();
    return { state: 'ready_for_review', images: draft.images.length };
  }

  if (page.url().startsWith(site + '/publish/publish') && await title.isVisible()) {
    return { state: 'editor_already_open' };
  }
  await page.goto(site + '/publish/publish?from=menu&target=image', { waitUntil: 'domcontentloaded' });
  if (!await signedIn(page)) return { state: 'check_login_or_account' };
  const files = page.locator('input[type="file"][multiple]').first();
  await files.setInputFiles(draft.images);
  await title.fill(draft.title);
  if (await title.inputValue() !== draft.title) throw Error('Title differs in creator center');
  await composer.click();
  for (const [index, line] of draft.body.trim().replace(/\r\n?/g, '\n').split('\n').entries()) {
    if (index) await page.keyboard.press('Enter');
    if (line) await page.keyboard.insertText(line);
  }
  if (normalize(await composer.innerText()) !== normalize(draft.body)) {
    throw Error('Body differs in creator center');
  }
  await page.keyboard.press('Enter');
  await page.keyboard.press('Enter');
  const missingTopics = [];
  for (const topic of draft.topics) {
    await page.getByRole('button', { name: '话题', exact: true }).click();
    await page.keyboard.insertText(topic);
    const option = page.getByRole('tooltip').filter({ visible: true })
      .getByText('#' + topic, { exact: true });
    if (await option.waitFor({ timeout: 8000 }).then(() => true, () => false)) {
      await option.click();
    } else {
      if (!(await composer.innerText()).trimEnd().endsWith('#' + topic)) throw Error('Unexpected topic editor state');
      for (const character of '#' + topic) await page.keyboard.press('Backspace');
      missingTopics.push(topic);
    }
  }
  const tags = await composer.locator('a.tiptap-topic[data-topic]').allTextContents();
  const actual = tags.map((tag) => tag.replace(/\[话题\]#?$/, '').trim());
  const expected = draft.topics.filter((tag) => !missingTopics.includes(tag)).map((tag) => '#' + tag);
  if (JSON.stringify(actual) !== JSON.stringify(expected)) throw Error('Topics differ in creator center');
  if (!await page.getByText('笔记预览', { exact: true }).isVisible()) throw Error('Preview did not open');
  return { state: 'prepared', images_selected: draft.images.length, topics: actual, missing_topics: missingTopics };
}

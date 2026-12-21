import { recordVisit } from './useRecordVisit.js'

export default function VisitLink({ thread, children, onRecorded, ...props }) {
  const record = () => recordVisit(thread.tid, thread.title)
    .then(() => onRecorded?.())
    .catch(error => console.warn('浏览记录保存失败', error))
  return <a {...props} onClickCapture={record} onAuxClick={event => {
    if (event.button === 1) record()
  }}>{children}</a>
}

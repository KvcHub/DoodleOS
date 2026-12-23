# Read by doodle-session and doodle-greeter-session before the screen starts.
# Virtual machines (QEMU, UTM) have a virtio graphics card, often without 3D. Drawing with OpenGL then happens in
# software that shows a frame before it's finished, which leaves half-drawn spots; plain software drawing doesn't.
# With 3D (the first feature bit, VIRGL) OpenGL stays, and the whole frame is drawn each time.
for f in /sys/bus/virtio/drivers/virtio_gpu/virtio*/features; do
  [ -r "$f" ] || continue
  case "$(cat "$f")" in
    # The pointer is drawn into the picture: not every virtual machine app shows the card's own one.
    0*) export WLR_RENDERER=pixman WLR_NO_HARDWARE_CURSORS=1 ;;
    *) export WLR_SCENE_DEBUG_DAMAGE=rerender ;;
  esac
  break
done

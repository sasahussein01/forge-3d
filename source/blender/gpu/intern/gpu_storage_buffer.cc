/* SPDX-FileCopyrightText: 2022 Blender Authors
 *
 * SPDX-License-Identifier: GPL-2.0-or-later */

/** \file
 * \ingroup gpu
 */

#include "MEM_guardedalloc.h"
#include <cstring>

#include "BLI_string.hh"

#include "BKE_global.hh"

#include "gpu_backend.hh"

#include "GPU_storage_buffer.hh"
#include "GPU_vertex_buffer.hh" /* For GPUUsageType. */

#include "gpu_context_private.hh"
#include "gpu_storage_buffer_private.hh"

namespace blender {

/* -------------------------------------------------------------------- */
/** \name Creation & Deletion
 * \{ */

namespace gpu {

StorageBuf::StorageBuf(size_t size, const char *name)
{
  size_in_bytes_ = usage_size_in_bytes_ = size;
  STRNCPY(name_, name);
}

StorageBuf::~StorageBuf()
{
  MEM_SAFE_DELETE_VOID(data_);
}

void StorageBuf::usage_size_set(size_t usage_size)
{
  BLI_assert(usage_size <= size_in_bytes_);
  usage_size_in_bytes_ = usage_size;
}

}  // namespace gpu

/** \} */

/* -------------------------------------------------------------------- */
/** \name C-API
 * \{ */

using namespace blender::gpu;

gpu::StorageBuf *GPU_storagebuf_create_ex(size_t size,
                                          const void *data,
                                          GPUUsageType usage,
                                          const char *name)
{
  StorageBuf *ssbo = GPUBackend::get()->storagebuf_alloc(size, usage, name);
  /* Direct init. */
  if (ssbo == nullptr) {
    return nullptr;
  }
  if (data != nullptr) {
    ssbo->update(data);
  }
  else if (G.debug & G_DEBUG_GPU) {
    /* Fill the buffer with poison values.
     * (NaN for floats, -1 for `int` and "max value" for `uint`). */
    Vector<uchar> uninitialized_data(size, 0xFF);
    ssbo->update(uninitialized_data.data());
  }

  return ssbo;
}

void GPU_storagebuf_free(gpu::StorageBuf *ssbo)
{
  delete ssbo;
}

/* A backend may hand back nullptr (dummy backend on unsupported GPUs).
 * Callers do not null-check, so every entry point below must tolerate it
 * instead of crashing during startup (DebugDraw::reset -> push_update). */

void GPU_storagebuf_usage_size_set(gpu::StorageBuf *ssbo, size_t usage_size)
{
  if (ssbo) {
    ssbo->usage_size_set(usage_size);
  }
}

size_t GPU_storagebuf_usage_size_get(const gpu::StorageBuf *ssbo)
{
  return ssbo ? ssbo->usage_size_get() : 0;
}

void GPU_storagebuf_update(gpu::StorageBuf *ssbo, const void *data)
{
  if (ssbo) {
    ssbo->update(data);
  }
}

void GPU_storagebuf_bind(gpu::StorageBuf *ssbo, int slot)
{
  if (ssbo) {
    ssbo->bind(slot);
  }
}

void GPU_storagebuf_unbind(gpu::StorageBuf *ssbo)
{
  if (ssbo) {
    ssbo->unbind();
  }
}

void GPU_storagebuf_debug_unbind_all()
{
  if (Context *ctx = Context::get()) {
    ctx->debug_unbind_all_ssbo();
  }
}

void GPU_storagebuf_clear_to_zero(gpu::StorageBuf *ssbo)
{
  GPU_storagebuf_clear(ssbo, 0);
}

void GPU_storagebuf_clear(gpu::StorageBuf *ssbo, uint32_t clear_value)
{
  if (ssbo) {
    ssbo->clear(clear_value);
  }
}

void GPU_storagebuf_copy_sub_from_vertbuf(
    gpu::StorageBuf *ssbo, gpu::VertBuf *src, uint dst_offset, uint src_offset, uint copy_size)
{
  if (ssbo) {
    ssbo->copy_sub(src, dst_offset, src_offset, copy_size);
  }
}

void GPU_storagebuf_sync_to_host(gpu::StorageBuf *ssbo)
{
  if (ssbo) {
    ssbo->async_flush_to_host();
  }
}

void GPU_storagebuf_read(gpu::StorageBuf *ssbo, void *data)
{
  if (ssbo) {
    ssbo->read(data);
  }
}

void GPU_storagebuf_sync_as_indirect_buffer(gpu::StorageBuf *ssbo)
{
  if (ssbo) {
    ssbo->sync_as_indirect_buffer();
  }
}

/** \} */

}  // namespace blender

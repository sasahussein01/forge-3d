/* SPDX-FileCopyrightText: 2023 Blender Authors
 *
 * SPDX-License-Identifier: GPL-2.0-or-later */

/** \file
 * \ingroup gpu
 */

#pragma once

#include "gpu_backend.hh"
#include "gpu_platform_private.hh"

#include "dummy_batch.hh"
#include "dummy_context.hh"
#include "dummy_framebuffer.hh"
#include "dummy_vertex_buffer.hh"

#include "gpu_storage_buffer_private.hh"

namespace blender::gpu {

/**
 * No-op storage buffer for the dummy backend.
 *
 * Returning nullptr from storagebuf_alloc() crashed startup on devices whose
 * Vulkan driver misses a required feature (e.g. Adreno 618 without timeline
 * semaphores): backend selection fell back to DummyBackend, then
 * DebugDraw::reset() called push_update() on the null buffer. Callers of the
 * GPU storage-buffer API do not null-check, so the dummy backend must hand
 * back a real object like it already does for batches and vertex buffers.
 */
class DummyStorageBuffer : public StorageBuf {
 public:
  DummyStorageBuffer(size_t size, const char *name) : StorageBuf(size, name) {}
  void update(const void * /*data*/) override {}
  void bind(int /*slot*/) override {}
  void unbind() override {}
  void clear(uint32_t /*clear_value*/) override {}
  void copy_sub(VertBuf * /*src*/,
                uint /*dst_offset*/,
                uint /*src_offset*/,
                uint /*copy_size*/) override
  {
  }
  void read(void * /*data*/) override {}
  void async_flush_to_host() override {}
  void sync_as_indirect_buffer() override {}
};

class DummyBackend : public GPUBackend {
 public:
  DummyBackend()
  {
    GPG.init(GPU_DEVICE_ANY,
             GPU_OS_ANY,
             GPU_DRIVER_ANY,
             GPU_SUPPORT_LEVEL_UNSUPPORTED,
             GPU_BACKEND_NONE,
             "Unknown",
             "",
             "",
             GPU_ARCHITECTURE_IMR);
  }
  void init_resources() override {}
  void delete_resources() override {}
  void compute_dispatch(int /*groups_x_len*/, int /*groups_y_len*/, int /*groups_z_len*/) override
  {
  }
  void compute_dispatch_indirect(StorageBuf * /*indirect_buf*/) override {}
  Context *context_alloc(GHOST_IWindow * /*ghost_window*/,
                         GHOST_IContext * /*ghost_context*/) override
  {
    return new DummyContext;
  }
  Batch *batch_alloc() override
  {
    return new DummyBatch;
  }
  Fence *fence_alloc() override
  {
    return nullptr;
  }
  WorkInFlight *work_in_flight_alloc(unsigned int /*max_in_flight*/) override
  {
    return nullptr;
  }
  FrameBuffer *framebuffer_alloc(const char *name) override
  {
    return new DummyFrameBuffer(name);
  }
  IndexBuf *indexbuf_alloc() override
  {
    return nullptr;
  }
  PixelBuffer *pixelbuf_alloc(size_t /*size*/) override
  {
    return nullptr;
  }
  QueryPool *querypool_alloc() override
  {
    return nullptr;
  }
  Shader *shader_alloc(const char * /*name*/) override
  {
    return nullptr;
  }
  Texture *texture_alloc(const char * /*name*/) override
  {
    return nullptr;
  }
  TexturePool *texturepool_alloc() override
  {
    return nullptr;
  }
  UniformBuf *uniformbuf_alloc(size_t /*size*/, const char * /*name*/) override
  {
    return nullptr;
  }
  StorageBuf *storagebuf_alloc(size_t size, GPUUsageType /*usage*/, const char *name) override
  {
    return new DummyStorageBuffer(size, name);
  }
  VertBuf *vertbuf_alloc() override
  {
    return new DummyVertexBuffer;
  }
  TopLevelAS *tlas_alloc(const char * /*name*/) override
  {
    return nullptr;
  }
  BottomLevelAS *blas_alloc(const char * /*name*/) override
  {
    return nullptr;
  }
  void shader_cache_dir_clear_old() override {}
  void render_begin() override {}
  void render_end() override {}
  void render_step(bool /*force_resource_release*/) override {}
};

}  // namespace blender::gpu
